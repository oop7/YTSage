from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QLocale, QObject, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QHeaderView, QSizePolicy, QTableWidget, QTableWidgetItem, QWidget

from ..utils.ytsage_config_manager import ConfigManager
from ..utils.ytsage_localization import _

if TYPE_CHECKING:
    from .ytsage_gui_main import YTSageApp


class FormatSignals(QObject):
    format_update = Signal(list)


class FormatTableMixin:
    def _calculate_column_width(self, label: str, min_width: int, padding: int) -> int:
        """Calculate responsive column width based on header text length."""
        self = cast("YTSageApp", self)
        font_metrics = QFontMetrics(self.format_table.horizontalHeader().font())
        text_width = font_metrics.horizontalAdvance(label)
        return max(text_width + padding, min_width)

    def _get_audio_codec_display(self, format_info: dict) -> str:
        """
        Generate a display string for audio codec information.
        Highlights EAC3/AC3 and other surround sound formats with channel info.
        """
        acodec = format_info.get("acodec")
        if not acodec or acodec == "none":
            return "N/A"
        
        channels = format_info.get("audio_channels")
        abr = format_info.get("abr")
        
        # Build codec string
        codec_str = str(acodec)
        
        # Add channel info for surround sound formats
        if channels:
            codec_str += f" ({channels}ch)"
        
        # Add bitrate if available
        if abr and isinstance(abr, (int, float)):
            if abr >= 1000:
                codec_str += f" {abr/1000:.1f}Mbps"
            else:
                codec_str += f" {int(abr)}kbps"
        
        return codec_str

    def _get_language_display(self, format_info: dict) -> str:
        """
        Extract and format language display string from format metadata.
        Handles format_note with bracketed language codes/names, direct language keys,
        or format string patterns.
        """
        format_note = str(format_info.get("format_note") or "").strip()
        if format_note:
            parts = [p.strip() for p in format_note.split(",")]
            for part in parts:
                if part.startswith("[") and "]" in part:
                    return part

        format_str = str(format_info.get("format") or "").strip()
        if format_str:
            import re
            match = re.search(r'(\[[a-zA-Z0-9_-]+\](?:\s*[^\,\|]+)?)', format_str)
            if match:
                return match.group(1).strip()

        lang = format_info.get("language")
        if lang and isinstance(lang, str) and lang.strip():
            return f"[{lang.strip()}]"

        return "N/A"

    @staticmethod
    def _language_code(format_info: dict) -> str:
        """Primary language subtag ('en-US' -> 'en'), or '' when untagged."""
        code = str(format_info.get("language") or "").strip().split("-")[0].lower()
        return "" if code in ("und", "zxx") else code

    @staticmethod
    def _language_name(code: str) -> str:
        locale = QLocale(code)
        if locale.language() == QLocale.Language.C:
            return code
        return f"{QLocale.languageToString(locale.language())} ({code})"

    def _populate_language_filter(self) -> None:
        """Offer the languages present in the current formats; restore the saved choice."""
        self = cast("YTSageApp", self)
        codes = sorted({self._language_code(f) for f in self.all_formats} - {""})
        saved = ConfigManager.get("format_language_filter") or ""

        all_text = _("formats.all_languages", default="All languages")
        if saved and saved not in codes:
            missing = _("formats.language_missing", default="no")
            all_text = f"{all_text} ({missing} {self._language_name(saved)})"

        combo = self.language_filter_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(all_text, "")
        for code in codes:
            combo.addItem(self._language_name(code), code)
        combo.setCurrentIndex(max(combo.findData(saved), 0))
        combo.blockSignals(False)
        combo.setVisible(True)

    def on_language_filter_changed(self) -> None:
        self = cast("YTSageApp", self)
        ConfigManager.set("format_language_filter", self.language_filter_combo.currentData() or "")
        self._audio_pick_overridden = False
        self.filter_formats()

    def _sync_language_selection(self, language: str) -> None:
        """Keep ticked rows consistent with the language filter.

        Hidden rows must never stay ticked, or they would be downloaded unseen.
        With a language chosen, a video without its own audio also gets that
        language's audio track ticked; otherwise the downloader would fall back
        to 'bestaudio', which may be another language.
        """
        self = cast("YTSageApp", self)
        rows = list(zip(self.format_checkboxes, self._row_formats))

        # Drop the tick this method added earlier; it is recomputed below.
        if self._auto_audio is not None:
            self._auto_audio.setChecked(False)
            self._auto_audio = None

        if not language:
            return

        matches = lambda f: self._language_code(f) in ("", language)

        for checkbox, f in rows:
            if checkbox.is_audio_only and not matches(f):
                checkbox.setChecked(False)

        video = next((cb for cb, f in rows if cb.isChecked() and not cb.is_audio_only), None)
        if video is not None and not matches(self._row_formats[self.format_checkboxes.index(video)]):
            video.setChecked(False)
            video = next((cb for cb, f in rows if not cb.is_audio_only and matches(f)), None)
            if video is not None:
                video.setChecked(True)

        if video is None or video.has_audio or self._audio_pick_overridden:
            return
        if any(cb.isChecked() for cb, f in rows if cb.is_audio_only):
            return

        candidates = [(cb, f) for cb, f in rows if cb.is_audio_only and self._language_code(f) == language]
        if not candidates:
            return

        def rank(item):
            f = item[1]
            preference = f.get("language_preference")
            return (
                "drc" not in str(f.get("format_id", "")).lower(),
                preference if preference is not None else -1,
                f.get("abr") or f.get("tbr") or 0,
            )

        self._auto_audio = max(candidates, key=rank)[0]
        self._auto_audio.setChecked(True)

    def _apply_column_widths(self, header_labels: list[str], is_playlist_mode: bool = False) -> None:
        """Apply responsive column widths to format table."""
        self = cast("YTSageApp", self)
        
        if is_playlist_mode:
            # Playlist mode: 6 columns
            configs = [
                {"min_width": 70, "padding": 40},   # Select
                {"min_width": 100, "padding": 30},  # Quality
                {"min_width": 100, "padding": 30},  # Resolution
                {"min_width": 60, "padding": 30},   # FPS
                {"min_width": 60, "padding": 30},   # HDR
                {"min_width": 100, "padding": 30},  # Audio
            ]
            
            self.format_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            calculated_width = self._calculate_column_width(header_labels[0], configs[0]["min_width"], configs[0]["padding"])
            self.format_table.setColumnWidth(0, calculated_width)
            
            # Remaining columns stretch
            for i in range(1, 6):
                self.format_table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        else:
            # Normal mode: 10 columns
            configs = [
                {"min_width": 70, "padding": 40, "stretch": False},   # Select - fixed
                {"min_width": 100, "padding": 30, "stretch": True},   # Quality - stretch
                {"min_width": 85, "padding": 30, "stretch": False},   # Extension - fixed
                {"min_width": 100, "padding": 30, "stretch": True},   # Resolution - stretch
                {"min_width": 90, "padding": 30, "stretch": True},    # File Size - stretch
                {"min_width": 100, "padding": 30, "stretch": True},   # Codec - stretch
                {"min_width": 100, "padding": 30, "stretch": True},   # Audio - stretch
                {"min_width": 120, "padding": 30, "stretch": True},   # Language - stretch
                {"min_width": 60, "padding": 30, "stretch": False},   # FPS - fixed
                {"min_width": 60, "padding": 30, "stretch": False},   # HDR - fixed
            ]
            
            # Apply column widths with mixed fixed and stretch modes
            for col_index, (label, config) in enumerate(zip(header_labels, configs)):
                calculated_width = self._calculate_column_width(label, config["min_width"], config["padding"])
                
                if config["stretch"]:
                    # Stretchable columns for flexible content
                    self.format_table.horizontalHeader().setSectionResizeMode(col_index, QHeaderView.ResizeMode.Stretch)
                else:
                    # Fixed columns for consistent sizing
                    self.format_table.horizontalHeader().setSectionResizeMode(col_index, QHeaderView.ResizeMode.Fixed)
                    self.format_table.setColumnWidth(col_index, calculated_width)

    def setup_format_table(self) -> QTableWidget:
        self = cast("YTSageApp", self)  # for autocompletion and type inference.

        self.format_signals = FormatSignals()
        # Format table with improved styling
        self.format_table = QTableWidget()
        self.format_table.setColumnCount(10)
        
        # Get translated header labels
        header_labels = [
            _("formats.select"),
            _("formats.quality"),
            _("formats.extension"),
            _("formats.resolution"),
            _("formats.file_size"),
            _("formats.codec"),
            _("formats.audio"),
            _("formats.language"),
            _("formats.fps"),
            _("formats.hdr"),
        ]
        self.format_table.setHorizontalHeaderLabels(header_labels)

        # Enable alternating row colors
        self.format_table.setAlternatingRowColors(True)

        # Apply responsive column widths
        self._apply_column_widths(header_labels, is_playlist_mode=False)

        # Set vertical header (row numbers) visible to false
        self.format_table.verticalHeader().setVisible(False)

        # Set selection mode to no selection (since we're using checkboxes)
        self.format_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        
        # Disable editing to prevent the selection box on double-click
        self.format_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        self.format_table.setStyleSheet(
            """
            QTableWidget {
                background-color: #1b2021;
                border: 2px solid #1b2021;
                border-radius: 4px;
                gridline-color: #1b2021;
            }
            QTableWidget::item {
                padding: 5px;
                border-bottom: 1px solid #1b2021;
            }
            QTableWidget::item:selected {
                background-color: transparent;
            }
            QHeaderView::section {
                background-color: #15181b;
                padding: 5px;
                border: 1px solid #1b2021;
                font-weight: bold;
                color: white;
            }
            /* Style alternating rows with more contrast */
            QTableWidget::item:alternate {
                background-color: #212529;
            }
            QTableWidget::item {
                background-color: #16191b;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border-radius: 8px;
            }
            QCheckBox::indicator:unchecked {
                border: 2px solid #666666;
                background: #15181b;
            }
            QCheckBox::indicator:checked {
                border: 2px solid #c90000;
                background: #c90000;
            }
            QWidget {
                background-color: transparent;
            }
        """
        )

        # Store format checkboxes and formats
        self.format_checkboxes = []
        self.all_formats = []
        self._row_format_type = []  # Track format type per row: 'video' or 'audio'
        self._row_formats = []  # Format dict per row, for language filtering
        self._auto_audio = None  # Audio checkbox ticked by the language filter
        self._audio_pick_overridden = False  # User chose audio rows by hand
        self._table_built = False  # Track if table has been built with current formats

        # Set table size policies
        self.format_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # Keep enough room for the header while allowing the surrounding
        # controls to remain visible on compact windows. The table scrolls
        # when its contents need more space.
        self.format_table.setMinimumHeight(120)

        # Connect the signal
        self.format_signals.format_update.connect(self._update_format_table)

        return self.format_table

    def filter_formats(self) -> None:
        self = cast("YTSageApp", self)  # for autocompletion and type inference.

        if not hasattr(self, "all_formats") or not self.all_formats:
            return

        if hasattr(self, "is_playlist") and self.is_playlist:
            for row in range(self.format_table.rowCount()):
                self.format_table.setRowHidden(row, False)
            return

        # Check if we need to rebuild the table (first time or formats changed)
        if not self._table_built:
            self._build_full_format_table()
            return

        language = self.language_filter_combo.currentData() or ""
        self._sync_language_selection(language)

        # Use row visibility for fast filtering instead of rebuilding table
        show_video = hasattr(self, "video_button") and self.video_button.isChecked()  # type: ignore[reportAttributeAccessIssue]
        show_audio = hasattr(self, "audio_button") and self.audio_button.isChecked()  # type: ignore[reportAttributeAccessIssue]

        for row, format_type in enumerate(self._row_format_type):
            shown = show_video if format_type == "video" else show_audio
            # Untagged rows (most video-only streams) stay visible under any language.
            wrong_language = language and self._language_code(self._row_formats[row]) not in ("", language)
            self.format_table.setRowHidden(row, not shown or bool(wrong_language))

    def _build_full_format_table(self) -> None:
        """Build the complete format table once with all formats."""
        self = cast("YTSageApp", self)  # for autocompletion and type inference.

        # Clear current table
        self.format_table.setRowCount(0)
        self.format_checkboxes.clear()
        self._row_format_type.clear()
        self._row_formats.clear()
        self._auto_audio = None
        self._audio_pick_overridden = False
        self._populate_language_filter()

        # Separate and filter formats
        video_formats = [f for f in self.all_formats if f.get("vcodec") != "none"]
        audio_formats = [
            f
            for f in self.all_formats
            if (f.get("vcodec") == "none" or "audio only" in str(f.get("format_note") or "").lower())
            and f.get("acodec") != "none"
            # Removed filesize requirement - many audio-only formats (including EAC3/AC3) may not have filesize in yt-dlp output
            # Include all audio formats to detect EAC3/AC3 and other surround sound codecs
        ]

        # Sort formats by quality
        def get_quality(f):
            if f.get("vcodec") != "none":
                resolution = f.get("resolution", "0x0")
                if resolution is None or not isinstance(resolution, str):
                    return 0
                try:
                    res = resolution.split("x")[-1]
                    return int(res)
                except (ValueError, IndexError):
                    return 0
            else:
                abr = f.get("abr") or 0
                return abr if isinstance(abr, (int, float)) else 0

        video_formats.sort(key=get_quality, reverse=True)
        audio_formats.sort(key=get_quality, reverse=True)

        # Combine: video first, then audio (maintains logical grouping)
        all_filtered = [(f, "video") for f in video_formats] + [(f, "audio") for f in audio_formats]

        # Build table with format type tracking
        self.format_table.setVisible(False)
        self._populate_format_table(all_filtered)
        self._table_built = True

        from ..utils.ytsage_config_manager import ConfigManager
        default_video_quality = ConfigManager.get("default_video_quality")
        
        # Auto-select the default or best format
        if self.format_checkboxes:
            found_default = False
            if default_video_quality:
                # Try to find a video format with the requested height (e.g. '1080')
                target_height = str(default_video_quality)
                # the formats are sorted by quality, so the first match is typically the best one for that height
                for idx, (f, fmt_type) in enumerate(all_filtered):
                    if fmt_type == "video":
                        res = str(f.get("resolution", ""))
                        if res.endswith(f"x{target_height}") or target_height in res:
                            self.format_checkboxes[idx].setChecked(True)
                            self.handle_checkbox_click(self.format_checkboxes[idx])
                            found_default = True
                            break
                        
            if not found_default:
                # Fallback to the first available format (which is the best quality since it's sorted)
                self.format_checkboxes[0].setChecked(True)
                self.handle_checkbox_click(self.format_checkboxes[0])

        # Apply initial visibility based on current button states
        self.filter_formats()
        
        # Animate table appearance
        if hasattr(self, "animate_widget_fade_in"):
            self.animate_widget_fade_in(self.format_table)
        else:
            self.format_table.setVisible(True)

    def _build_playlist_preset_table(self) -> None:
        """Build the playlist table with hardcoded universal presets."""
        self = cast("YTSageApp", self)

        self.format_table.setRowCount(0)
        self.format_checkboxes.clear()
        self._row_format_type.clear()
        self._row_formats.clear()
        self._auto_audio = None
        self.language_filter_combo.setVisible(False)

        self.format_table.setColumnCount(6)
        header_labels = [_("formats.select"), _("formats.quality"), _("formats.resolution"), _("formats.fps"), _("formats.hdr"), _("formats.audio")]
        self.format_table.setHorizontalHeaderLabels(header_labels)
        self._apply_column_widths(header_labels, is_playlist_mode=True)

        preset_rows = [
            {"quality": "Best Available", "resolution": "Max Quality", "format_id": "bestvideo+bestaudio/best"},
            {"quality": "2160p (4K)", "resolution": "≤ 3840x2160", "format_id": "bestvideo[height<=2160]+bestaudio/best/best[height<=2160]"},
            {"quality": "1440p (2K)", "resolution": "≤ 2560x1440", "format_id": "bestvideo[height<=1440]+bestaudio/best/best[height<=1440]"},
            {"quality": "1080p (Full HD)", "resolution": "≤ 1920x1080", "format_id": "bestvideo[height<=1080]+bestaudio/best/best[height<=1080]"},
            {"quality": "720p (HD)", "resolution": "≤ 1280x720", "format_id": "bestvideo[height<=720]+bestaudio/best/best[height<=720]"},
            {"quality": "480p", "resolution": "≤ 854x480", "format_id": "bestvideo[height<=480]+bestaudio/best/best[height<=480]"},
            {"quality": "360p", "resolution": "≤ 640x360", "format_id": "bestvideo[height<=360]+bestaudio/best/best[height<=360]"},
            {"quality": "240p", "resolution": "≤ 426x240", "format_id": "bestvideo[height<=240]+bestaudio/best/best[height<=240]"},
            {"quality": "144p", "resolution": "≤ 256x144", "format_id": "bestvideo[height<=144]+bestaudio/best/best[height<=144]"},
            {"quality": "Lowest Available", "resolution": "Worst Available", "format_id": "worstvideo+bestaudio/worst"},
        ]

        for preset in preset_rows:
            row = self.format_table.rowCount()
            self.format_table.insertRow(row)
            self._row_format_type.append("video")

            checkbox = QCheckBox()
            checkbox.setStyleSheet("QCheckBox { margin-left: 8px; }")
            checkbox.format_id = preset["format_id"]
            checkbox.is_audio_only = False
            checkbox.has_audio = False
            checkbox.clicked.connect(lambda checked, cb=checkbox: self.handle_checkbox_click(cb))
            self.format_checkboxes.append(checkbox)

            checkbox_container = QWidget()
            checkbox_layout = QHBoxLayout(checkbox_container)
            checkbox_layout.addWidget(checkbox)
            checkbox_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            checkbox_layout.setContentsMargins(0, 0, 0, 0)
            self.format_table.setCellWidget(row, 0, checkbox_container)

            quality_item = QTableWidgetItem(preset["quality"])
            if preset["quality"] == "Best Available":
                quality_item.setForeground(QColor("#00ff00"))
            elif preset["quality"].startswith("2160p") or preset["quality"].startswith("1440p"):
                quality_item.setForeground(QColor("#00cc00"))
            elif preset["quality"].startswith("1080p") or preset["quality"].startswith("720p"):
                quality_item.setForeground(QColor("#ffaa00"))
            else:
                quality_item.setForeground(QColor("#ff5555"))
            self.format_table.setItem(row, 1, quality_item)

            self.format_table.setItem(row, 2, QTableWidgetItem(preset["resolution"]))
            self.format_table.setItem(row, 3, QTableWidgetItem("Auto"))
            self.format_table.setItem(row, 4, QTableWidgetItem("Auto"))

            audio_item = QTableWidgetItem(_("formats.will_merge_audio"))
            audio_item.setForeground(QColor("#ffa500"))
            self.format_table.setItem(row, 5, audio_item)

        self._table_built = True

        if self.format_checkboxes:
            self.format_checkboxes[0].setChecked(True)
            self.handle_checkbox_click(self.format_checkboxes[0])

        if hasattr(self, "animate_widget_fade_in"):
            self.animate_widget_fade_in(self.format_table)
        else:
            self.format_table.setVisible(True)

    def _populate_format_table(self, formats_with_types: list) -> None:
        """Populate the format table with formats and their types."""
        self = cast("YTSageApp", self)  # for autocompletion and type inference.

        is_playlist_mode = hasattr(self, "is_playlist") and self.is_playlist  # type: ignore[reportAttributeAccessIssue]

        # Configure columns based on mode
        if is_playlist_mode:
            self.format_table.setColumnCount(6)
            header_labels = [_("formats.select"), _("formats.quality"), _("formats.resolution"), _("formats.fps"), _("formats.hdr"), _("formats.audio")]
            self.format_table.setHorizontalHeaderLabels(header_labels)

            # Configure column visibility and resizing for playlist mode
            self.format_table.setColumnHidden(6, True)
            self.format_table.setColumnHidden(7, True)
            self.format_table.setColumnHidden(8, True)
            self.format_table.setColumnHidden(9, True)

            # Apply responsive column widths for playlist mode
            self._apply_column_widths(header_labels, is_playlist_mode=True)

        else:
            self.format_table.setColumnCount(10)
            header_labels = [
                _("formats.select"),
                _("formats.quality"),
                _("formats.extension"),
                _("formats.resolution"),
                _("formats.file_size"),
                _("formats.codec"),
                _("formats.audio"),
                _("formats.language"),
                _("formats.fps"),
                _("formats.hdr"),
            ]
            self.format_table.setHorizontalHeaderLabels(header_labels)
            for i in range(10):
                self.format_table.setColumnHidden(i, False)
            self._apply_column_widths(header_labels, is_playlist_mode=False)

        for f, format_type in formats_with_types:
            row = self.format_table.rowCount()
            self.format_table.insertRow(row)
            self._row_format_type.append(format_type)
            self._row_formats.append(f)

            # Create checkbox widget
            checkbox = QCheckBox()
            checkbox.setStyleSheet("QCheckBox { margin-left: 8px; }")
            checkbox.format_id = f["format_id"]
            checkbox.is_audio_only = f.get("vcodec") == "none"
            checkbox.has_audio = f.get("acodec") != "none"
            if checkbox.is_audio_only and not is_playlist_mode:
                checkbox.setToolTip(_("formats.audio_track_tooltip"))
            checkbox.clicked.connect(lambda checked, cb=checkbox: self.handle_checkbox_click(cb))
            self.format_checkboxes.append(checkbox)

            # Create a container widget for the checkbox
            checkbox_container = QWidget()
            checkbox_layout = QHBoxLayout(checkbox_container)
            checkbox_layout.addWidget(checkbox)
            checkbox_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            checkbox_layout.setContentsMargins(0, 0, 0, 0)
            self.format_table.setCellWidget(row, 0, checkbox_container)

            # Quality label with color coding
            quality_label = self.get_quality_label(f)
            if is_playlist_mode and f.get("vcodec") != "none":
                quality_label = f"≤ {quality_label}"
                
            quality_item = QTableWidgetItem(quality_label)
            # Set color based on quality (check multiple language terms)
            quality_lower = quality_label.lower()
            if any(term.lower() in quality_lower for term in ["Best", "Óptima", "Mejor", "Melhor", "Лучшее", "最佳", "Beste", "Meilleure", "सर्वोत्तम", "Terbaik", "En iyi", "Najlepsza", "Najlepszy", "Najlepsze", "Migliore", "Miglior", "الأفضل", "أفضل", "最高"]):
                quality_item.setForeground(QColor("#00ff00"))  # Green for best quality
            elif any(term.lower() in quality_lower for term in ["High", "Alta", "Alto", "Áudio Alto", "Audio Alto", "Высокое", "高清", "高质量", "Hoch", "Haute", "Élevé", "Audio élevé", "उच्च", "उच्च ऑडियो", "Tinggi", "Audio tinggi", "Yüksek", "Yüksek ses", "Wysoka", "Wysoki", "Wysokie", "Audio alto", "عالية", "عالي", "صوت عالي", "高", "高音質"]):
                quality_item.setForeground(QColor("#00cc00"))  # Light green for high quality
            elif any(term.lower() in quality_lower for term in ["Medium", "Media", "Medio", "Média", "Áudio Médio", "Audio Medio", "Среднее", "中等", "Mittel", "Moyenne", "Audio moyen", "मध्यम", "मध्यम ऑडियो", "Sedang", "Audio sedang", "Orta", "Orta ses", "Średnia", "Średni", "Średnie", "Audio medio", "متوسطة", "متوسط", "صوت متوسط", "中", "中音質"]):
                quality_item.setForeground(QColor("#ffaa00"))  # Orange for medium quality
            elif any(term.lower() in quality_lower for term in ["Low", "Baja", "Bajo", "Baixa", "Áudio Baixo", "Audio Bajo", "Низкое", "低质量", "Niedrig", "Niedriges Audio", "Faible", "Audio faible", "Qualité faible", "निम्न", "निम्न ऑडियो", "निम्न गुणवत्ता", "Rendah", "Audio rendah", "Kualitas rendah", "Düşük", "Düşük ses", "Düşük kalite", "Niska", "Niski", "Niskie", "Bassa", "Audio basso", "Bassa qualità", "منخفضة", "منخفض", "صوت منخفض", "جودة منخفضة", "低", "低音質", "低品質"]):
                quality_item.setForeground(QColor("#ff5555"))  # Red for low quality
            self.format_table.setItem(row, 1, quality_item)

            # Resolution
            resolution = f.get("resolution") or "N/A"
            if not isinstance(resolution, str):
                resolution = str(resolution)
            
            if is_playlist_mode and f.get("vcodec") != "none" and resolution != "N/A":
                resolution = f"≤ {resolution}"

            if is_playlist_mode:
                # Column 2 for playlist mode: Resolution
                self.format_table.setItem(row, 2, QTableWidgetItem(resolution))

                # Column 3: FPS (Frame Rate)
                fps_value = f.get("fps")
                if fps_value is not None and fps_value >= 1:
                    fps_text = f"{fps_value:.0f}fps"
                else:
                    fps_text = "N/A"
                fps_item = QTableWidgetItem(fps_text)
                if fps_value and fps_value >= 60:
                    fps_item.setForeground(QColor("#00ff00"))
                elif fps_value and fps_value >= 30:
                    fps_item.setForeground(QColor("#ffaa00"))
                elif fps_value and fps_value >= 1:
                    fps_item.setForeground(QColor("#ff5555"))
                else:
                    fps_item.setForeground(QColor("#888888"))
                self.format_table.setItem(row, 3, fps_item)

                # Column 4: HDR
                if f.get("vcodec") == "none":
                    hdr_text = "N/A"
                    hdr_item = QTableWidgetItem(hdr_text)
                    hdr_item.setForeground(QColor("#888888"))
                else:
                    hdr_value = f.get("dynamic_range")
                    if hdr_value and hdr_value != "SDR":
                        hdr_text = hdr_value
                        hdr_item = QTableWidgetItem(hdr_text)
                        hdr_item.setForeground(QColor("#00ffff"))
                    else:
                        hdr_text = "SDR"
                        hdr_item = QTableWidgetItem(hdr_text)
                        hdr_item.setForeground(QColor("#888888"))
                self.format_table.setItem(row, 4, hdr_item)
            else:
                # Extension for normal mode (column 2)
                extension = str(f.get("ext") or "")
                self.format_table.setItem(row, 2, QTableWidgetItem(extension.upper()))

            # Audio Status column
            needs_audio = f.get("acodec") == "none" and f.get("vcodec") != "none"
            acodec = f.get("acodec")
            
            # Enhanced audio status with support for surround sound formats (EAC3/AC3)
            if needs_audio:
                audio_status = _("formats.will_merge_audio")
                audio_color = QColor("#ffa500")
            elif f.get("vcodec") != "none":
                # Video format with audio
                if acodec in ["ac3", "eac3"]:
                    # Highlight surround sound codecs
                    channels = f.get("audio_channels", "")
                    if channels:
                        audio_status = f"{_('formats.has_audio')} - {acodec.upper()} {channels}ch"
                    else:
                        audio_status = f"{_('formats.has_audio')} - {acodec.upper()}"
                    audio_color = QColor("#00ccff")  # Cyan for surround sound
                else:
                    audio_status = _("formats.has_audio")
                    audio_color = QColor("#00cc00")
            else:
                # Audio-only format
                if acodec in ["ac3", "eac3"]:
                    # Highlight surround sound audio-only
                    channels = f.get("audio_channels", "")
                    if channels:
                        audio_status = f"{acodec.upper()} {channels}ch"
                    else:
                        audio_status = acodec.upper()
                    audio_color = QColor("#00ccff")  # Cyan for surround sound
                else:
                    audio_status = _("formats.audio_only")
                    audio_color = QColor("#cccccc")
            
            audio_item = QTableWidgetItem(audio_status)
            audio_item.setForeground(audio_color)
            audio_column_index = 5 if is_playlist_mode else 6
            self.format_table.setItem(row, audio_column_index, audio_item)

            # Populate columns only shown in non-playlist mode
            if not is_playlist_mode:
                # Column 3: Resolution
                self.format_table.setItem(row, 3, QTableWidgetItem(resolution))

                # Column 4: File Size
                size_bytes = f.get("filesize") or f.get("filesize_approx")
                if size_bytes and isinstance(size_bytes, (int, float)) and size_bytes > 0:
                    prefix = "~" if not f.get("filesize") and f.get("filesize_approx") else ""
                    filesize = f"{prefix}{size_bytes / 1024 / 1024:.2f} MB"
                else:
                    filesize = "N/A"
                self.format_table.setItem(row, 4, QTableWidgetItem(filesize))

                # Column 5: Codec
                if f.get("vcodec") == "none":
                    # Audio-only format - display codec with channel info
                    codec = str(f.get("acodec") or "N/A")
                    # Add audio channel information if available (e.g., for 5.1 detection)
                    channels = f.get("audio_channels")
                    if channels:
                        codec += f" ({channels}ch)"
                else:
                    # Video format - display video codec and audio codec if present
                    codec = str(f.get("vcodec") or "N/A")
                    if f.get("acodec") != "none":
                        acodec = str(f.get("acodec") or "N/A")
                        # Add audio channel info for video with audio
                        channels = f.get("audio_channels")
                        if channels:
                            acodec += f" ({channels}ch)"
                        codec += f" / {acodec}"
                self.format_table.setItem(row, 5, QTableWidgetItem(codec))

                # Column 7: Language
                lang_text = self._get_language_display(f)
                lang_item = QTableWidgetItem(lang_text)
                if lang_text != "N/A":
                    lang_item.setForeground(QColor("#4cc9f0"))
                else:
                    lang_item.setForeground(QColor("#888888"))
                self.format_table.setItem(row, 7, lang_item)

                # Column 8: FPS (Frame Rate)
                fps_value = f.get("fps")
                if fps_value is not None and fps_value >= 1:
                    fps_text = f"{fps_value:.0f}fps"
                else:
                    fps_text = "N/A"

                fps_item = QTableWidgetItem(fps_text)
                if fps_value and fps_value >= 60:
                    fps_item.setForeground(QColor("#00ff00"))
                elif fps_value and fps_value >= 30:
                    fps_item.setForeground(QColor("#ffaa00"))
                elif fps_value and fps_value >= 1:
                    fps_item.setForeground(QColor("#ff5555"))
                else:
                    fps_item.setForeground(QColor("#888888"))
                self.format_table.setItem(row, 8, fps_item)

                # Column 9: HDR (Dynamic Range)
                if f.get("vcodec") == "none":
                    hdr_text = "N/A"
                    hdr_item = QTableWidgetItem(hdr_text)
                    hdr_item.setForeground(QColor("#888888"))
                else:
                    hdr_value = f.get("dynamic_range")
                    if hdr_value and hdr_value != "SDR":
                        hdr_text = hdr_value
                        hdr_item = QTableWidgetItem(hdr_text)
                        hdr_item.setForeground(QColor("#00ffff"))
                    else:
                        hdr_text = "SDR"
                        hdr_item = QTableWidgetItem(hdr_text)
                        hdr_item.setForeground(QColor("#888888"))
                self.format_table.setItem(row, 9, hdr_item)

    def _update_format_table(self, formats) -> None:
        """Signal handler that triggers a full table rebuild when formats change."""
        self = cast("YTSageApp", self)  # for autocompletion and type inference.
        
        # Mark table as needing rebuild and trigger it
        self._table_built = False
        if hasattr(self, "is_playlist") and self.is_playlist:
            self._build_playlist_preset_table()
        else:
            self._build_full_format_table()

    def handle_checkbox_click(self, clicked_checkbox) -> None:
        self = cast("YTSageApp", self)  # for autocompletion and type inference.

        is_audio_row = getattr(clicked_checkbox, "is_audio_only", False)
        is_playlist_mode = hasattr(self, "is_playlist") and self.is_playlist

        if is_playlist_mode:
            # Playlist presets are mutually exclusive - unchanged legacy
            # single-selection behavior.
            for checkbox in self.format_checkboxes:
                if checkbox != clicked_checkbox:
                    checkbox.setChecked(False)
            return

        if is_audio_row:
            # Audio tracks are independent multi-select toggles: picking one
            # (or several) never touches the chosen video quality, nor any
            # other audio track already picked.
            self._audio_pick_overridden = True
            # A hand-picked track replaces the automatic one rather than adding to it.
            if self._auto_audio is not None and self._auto_audio is not clicked_checkbox:
                self._auto_audio.setChecked(False)
            self._auto_audio = None
            return

        # Video row: single-select among video rows only - never clears any
        # audio track selection.
        for checkbox in self.format_checkboxes:
            if checkbox != clicked_checkbox and not getattr(checkbox, "is_audio_only", False):
                checkbox.setChecked(False)

        # A different video row may or may not need a separate audio track.
        if self._table_built:
            self._sync_language_selection(self.language_filter_combo.currentData() or "")

    def get_selected_format(self):
        self = cast("YTSageApp", self)  # for autocompletion and type inference.

        video_checkbox = None
        audio_checkboxes = []
        for checkbox in self.format_checkboxes:
            if not checkbox.isChecked():
                continue
            if getattr(checkbox, "is_audio_only", False):
                audio_checkboxes.append(checkbox)
            else:
                video_checkbox = checkbox

        if video_checkbox is not None:
            return {
                "format_id": video_checkbox.format_id,
                "is_audio_only": False,
                "has_audio": getattr(video_checkbox, "has_audio", False),
                # One or more audio tracks to merge with the video. Empty
                # means "no explicit pick" -> the downloader keeps
                # defaulting to the best available audio (unchanged).
                "audio_format_ids": [cb.format_id for cb in audio_checkboxes],
            }

        if audio_checkboxes:
            # No video picked: pure audio download. The first picked track
            # is the primary format; any additional ones picked alongside it
            # get merged in as extra audio tracks in the same file.
            chosen = audio_checkboxes[0]
            return {
                "format_id": chosen.format_id,
                "is_audio_only": True,
                "has_audio": True,
                "audio_format_ids": [cb.format_id for cb in audio_checkboxes[1:]],
            }

        return None

    def update_format_table(self, formats) -> None:
        self = cast("YTSageApp", self)  # for autocompletion and type inference.

        self.all_formats = formats
        self._table_built = False  # Reset flag to trigger rebuild with new formats
        self.format_signals.format_update.emit(formats)

    def get_quality_label(self, format_info) -> str:
        """Determine quality label based on format information"""
        self = cast("YTSageApp", self)  # for autocompletion and type inference.
        
        if format_info.get("vcodec") == "none":
            # Audio quality
            abr = format_info.get("abr") or 0
            if not isinstance(abr, (int, float)):
                abr = 0
            if abr >= 256:
                return _("formats.best_audio")
            elif abr >= 192:
                return _("formats.high_audio")
            elif abr >= 128:
                return _("formats.medium_audio")
            else:
                return _("formats.low_audio")
        else:
            # Video quality
            height = 0
            resolution = format_info.get("resolution", "")
            if resolution:
                try:
                    parts = resolution.split("x")
                    if len(parts) == 2:
                        # Use the smaller dimension to correctly classify vertical videos
                        height = min(int(parts[0]), int(parts[1]))
                except:
                    pass

            if height == 0 and format_info.get("height"):
                try:
                    height = int(format_info.get("height"))
                except (ValueError, TypeError):
                    height = 0

            if height >= 2160:
                return _("formats.best_4k")
            elif height >= 1440:
                return _("formats.best_2k")
            elif height >= 1080:
                return _("formats.high_1080p")
            elif height >= 720:
                return _("formats.high_720p")
            elif height >= 480:
                return _("formats.medium_480p")
            else:
                return _("formats.low_quality")

