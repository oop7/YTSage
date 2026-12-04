"""
Localization Manager Module
==========================

This module provides centralized localization support for YTSage application.
It handles loading language files, switching languages, and retrieving localized strings.

Features
--------
- Thread-safe operations for getting localized text
- Fallback to English when translation is missing
- Support for multiple languages via JSON files
- Dynamic language switching without restart
- Nested key support with dot notation

Usage
-----
from .ytsage_localization import LocalizationManager

# Get localized text
text = LocalizationManager.get_text("download.ready")
button_text = LocalizationManager.get_text("buttons.download")

# Change language
LocalizationManager.set_language("es")

# Get available languages
languages = LocalizationManager.get_available_languages()
"""

import json
import re
import threading
from pathlib import Path
from typing import Any, Dict


_UI_EMOJI_PREFIX = re.compile(
    r"^\s*(?:🚀|✅|⚠️|❌|📂|📁|🔄|📦|🔐|🔍|🔧)\s*"
)

from .ytsage_logger import logger


class LocalizationManager:
    """
    Thread-safe localization manager for YTSage.
    
    Handles loading, caching, and retrieving localized strings from JSON language files.
    """
    
    _lock = threading.RLock()
    _current_language = "en"
    _languages: Dict[str, Dict[str, Any]] = {}
    _languages_dir = Path(__file__).parent.parent / "languages"
    
    # Fallback English strings embedded in code
    _fallback_strings = {
        "app": {
            "title": "YTSage",
            "version": "v{version}",
            "ready": "Ready"
        },
        "buttons": {
            "download": "Download",
            "add_to_queue": "Add to queue",
            "queue": "Queue",
            "pause": "Pause", 
            "resume": "Resume",
            "cancel": "Cancel",
            "browse": "Browse",
            "clear": "Clear",
            "ok": "OK",
            "apply": "Apply",
            "reset_all": "Reset All Settings",
            "close": "Close",
            "diagnostics": "Network Diagnostics"
        },
        "dialogs": {
            "custom_options": "Custom Options",
            "settings": "Settings"
        },
        "playlist": {
            "reverse_order": "Reverse playlist order",
            "reverse_order_tooltip": "Download selected videos from last to first"
        },
        "settings": {
            "generic_mode": "Generic Mode",
            "enable_generic_mode": "Enable Generic Mode (support non-YouTube sites)",
            "generic_mode_help": "Allows downloading from Dailymotion, CBC Gem, and other sites supported by yt-dlp.",
            "notification_sounds": "Notification Sounds",
            "play_notification_sound": "Play notification sound when download completes",
            "app_updates_title": "YTSage Updates",
            "check_app_updates": "Check for YTSage updates on startup",
            "check_beta_updates": "Receive Beta Updates",
            "preferred_subtitle_format": "Preferred Subtitle Format:",
            "reset_all_settings_title": "Reset All Settings",
            "reset_all_settings_message": "Reset all settings to their defaults? This cannot be undone.",
            "reset_all_settings_done": "All settings have been reset to their defaults.",
            "configuration": "Configuration",
            "export_settings": "Export Settings",
            "import_settings": "Import Settings",
            "import_confirmation": "Importing settings will replace your current settings. Continue?",
            "export_success_title": "Settings Exported",
            "export_success_message": "Settings were exported successfully.",
            "import_success_title": "Settings Imported",
            "import_success_message": "Settings were imported successfully.",
            "export_error_message": "Could not export settings: {error}",
            "import_error_message": "Could not import settings: {error}"
        },
        "tabs": {
            "cookies": "Login with Cookies",
            "custom_command": "Custom Command", 
            "proxy": "Proxy",
            "language": "Language"
        },
        "cookies": {
            "browser_cookie_note": "If Chrome or Brave cookie extraction fails, export a Netscape-format cookies.txt file with a trusted browser extension and select 'Use cookie file'. Firefox direct extraction is often more reliable."
        },
        "youtube_player_client": {
            "group_title": "YouTube player client",
            "help_text": "Auto keeps YTSage's current behavior. Other options force a specific client and may change available formats or require authentication or PO tokens. Use them to troubleshoot.",
            "label": "Player client:",
            "auto": "Auto (current behavior)",
            "web_safari": "Web (Safari, requires cookies)",
            "web_embedded": "Web embedded",
            "ios_producer": "iOS Producer",
            "visionos": "visionOS",
            "tv_samsung": "TV (Samsung)",
        },
        "main_ui": {
            "url_placeholder": "Enter YouTube video or playlist URL",
            "url_placeholder_generic": "Enter video or playlist URL from any supported site",
            "embed": "Embed",
            "embed_chapters_compact": "Chapters",
            "embed_metadata": "Embed Metadata",
            "embed_metadata_compact": "Metadata",
            "embed_thumbnail": "Embed Thumbnail",
            "embed_thumbnail_compact": "Thumbnail",
            "settings_tooltip": "Current Path: {path}\nSpeed Limit: {speed_limit}",
            "speed_limit_none": "None"
        },
        "language": {
            "select_language": "Select Language:",
            "current_language": "Current language: {language}",
            "restart_required": "Language changes will take effect after restarting the application.",
            "english": "English",
            "spanish": "Español (Spanish)",
            "portuguese": "Português (Portuguese)",
            "russian": "Русский (Russian)",
            "chinese": "中文 (简体) (Chinese Simplified)",
            "german": "Deutsch (German)",
            "french": "Français (French)",
            "hindi": "हिन्दी (Hindi)",
            "indonesian": "Bahasa Indonesia (Indonesian)",
            "turkish": "Türkçe (Turkish)",
            "polish": "Polski (Polish)",
            "italian": "Italiano (Italian)",
            "arabic": "العربية (Arabic)",
            "japanese": "日本語 (Japanese)"
        },
        "download": {
            "preparing": "🚀 Preparing your download...",
            "playlist_progress": "Playlist {current}/{total}",
            "completed": "✅ Download completed!",
            "video_completed": "✅ Video download completed!",
            "audio_completed": "✅ Audio download completed!", 
            "subtitle_completed": "✅ Subtitle download completed!",
            "please_set_path": "Please set a download path using 'Change Path'",
            "please_enter_url": "Please enter a URL",
            "please_enter_url_and_path": "Please enter URL and set download path",
            "please_select_format": "Please select a format",
            "already_in_progress": "A download is already in progress."
        },
        "queue": {
            "title": "Download queue",
            "empty": "The download queue is empty.",
            "untitled": "Untitled download",
            "add_success": "Added to download queue.",
            "start": "Start queue",
            "remove": "Remove",
            "clear_finished": "Clear finished",
            "status_queued": "Queued",
            "status_downloading": "Downloading",
            "status_completed": "Completed",
            "status_failed": "Failed",
            "status_cancelled": "Cancelled",
            "started": "Download queue started.",
            "all_done": "All queued downloads completed.",
            "all_done_with_failures": "Queue finished, but one or more downloads failed.",
        },
        "formats": {
            "show_formats": "Show formats:",
            "language": "Language"
        },
        "errors": {
            "download_failed_return_code_conflict": "Download failed with return code {return_code}. This may be due to a conflict with multiple yt-dlp installations. Try uninstalling any system-installed yt-dlp (e.g. through snap or apt) and restart the application.",
            "download_failed_return_code": "Download failed with return code {return_code}",
            "direct_command_error": "Error in direct command: {error}"
        },
        "diagnostics": {
            "title": "Network Diagnostics",
            "explanation": "These checks run on your computer and do not upload your URL or cookies. They help identify whether the problem is local connectivity, a proxy, cookies, or yt-dlp.",
            "url_label": "URL for the lightweight yt-dlp test:",
            "run": "Run Diagnostics",
            "url_required": "Enter a URL before running diagnostics.",
            "running": "Running diagnostics...",
            "waiting": "Waiting",
            "connection_status": "YouTube connectivity: {status}",
            "ip_status": "Public IP/country: {status}",
            "extraction_status": "yt-dlp extraction: {status}",
            "recommendations": "Recommended next steps",
            "advice_direct_failed": "YouTube could not be reached directly. Disable your VPN/proxy and test again, or try a different VPN/proxy location if your network blocks YouTube.",
            "advice_proxy_failed": "The configured proxy could not reach YouTube. Disable it or change the proxy/VPN server and test again.",
            "advice_cookies": "yt-dlp requires authentication for this request. Enable cookies from Custom Options → Cookies, then run the test again.",
            "advice_extraction_failed": "yt-dlp could not extract this video. Try enabling cookies, then disable or change your VPN/proxy and run the test again.",
            "advice_all_ok": "No connectivity or extraction issue was detected.",
            "direct_connection": "Direct connection",
            "main_proxy": "Main proxy",
            "geo_proxy": "Geo-verification proxy",
            "youtube_reachable": "YouTube reachable (HTTP {code})",
            "youtube_http_error": "YouTube returned HTTP {code}",
            "public_ip": "Public IP/country",
            "pass_marker": "PASS",
            "fail_marker": "FAIL",
            "unavailable": "Unavailable",
            "unknown_title": "Unknown title",
            "no_details": "No error details returned",
            "invalid_ytdlp_output": "yt-dlp returned invalid JSON",
            "unexpected_error": "Diagnostics failed unexpectedly: {error}"
        },
        "about": {
            "open_logs": "Open Logs",
            "logs_tooltip": "Open application logs folder",
            "refresh": "Refresh",
            "telegram": "Telegram: {channel}",
            "sponsor": "Support: {sponsor}"
        }
    }
    
    @classmethod
    def _ensure_languages_dir(cls) -> None:
        """Ensure the languages directory exists."""
        cls._languages_dir.mkdir(exist_ok=True)
    
    @classmethod
    def _load_language(cls, language_code: str) -> Dict[str, Any]:
        """
        Load a language file from disk.
        
        Args:
            language_code: The language code (e.g., 'en', 'es')
            
        Returns:
            Dictionary containing the language strings, or empty dict if not found
        """
        language_file = cls._languages_dir / f"{language_code}.json"
        
        if not language_file.exists():
            logger.warning(f"Language file not found: {language_file}")
            return {}
            
        try:
            with open(language_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.error(f"Failed to load language file {language_file}: {e}")
            return {}
    
    @classmethod
    def _get_nested_value(cls, data: Dict[str, Any], key: str) -> Any:
        """
        Get a nested value from dictionary using dot notation.
        
        Args:
            data: Dictionary to search in
            key: Dot-separated key (e.g., "app.title")
            
        Returns:
            The value if found, None otherwise
        """
        parts = key.split(".")
        value = data
        
        for part in parts:
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                return None
                
        return value
    
    @classmethod
    def get_text(cls, key: str, **kwargs) -> str:
        """
        Get localized text for the given key.
        
        Args:
            key: Dot-separated key for the text (e.g., "app.title")
            **kwargs: Format parameters for the text
            
        Returns:
            Localized text, with fallback to English if not found
        """
        default_text = kwargs.pop("default", None)

        with cls._lock:
            # Load current language if not cached
            if cls._current_language not in cls._languages:
                cls._languages[cls._current_language] = cls._load_language(cls._current_language)
            
            # Try to get from current language
            current_lang_data = cls._languages.get(cls._current_language, {})
            text = cls._get_nested_value(current_lang_data, key)
            
            # Fallback to embedded English strings
            if text is None:
                text = cls._get_nested_value(cls._fallback_strings, key)
            
            if text is None:
                text = default_text

            # Final fallback to key itself
            if text is None:
                logger.warning(f"Localization key not found: {key}")
                text = key
            
            # Format the text with provided parameters
            if kwargs and isinstance(text, str):
                try:
                    text = text.format(**kwargs)
                except (KeyError, ValueError) as e:
                    logger.warning(f"Failed to format localized text '{key}': {e}")
            
            normalized_text = _UI_EMOJI_PREFIX.sub("", str(text))
            if normalized_text:
                return normalized_text

            fallback_text = cls._get_nested_value(cls._fallback_strings, key)
            if fallback_text is not None:
                return _UI_EMOJI_PREFIX.sub("", str(fallback_text))
            return normalized_text
    
    @classmethod
    def set_language(cls, language_code: str) -> None:
        """
        Set the current language.
        
        Args:
            language_code: The language code to set (e.g., 'en', 'es')
        """
        with cls._lock:
            if language_code != cls._current_language:
                cls._current_language = language_code
                # Clear cache to force reload
                cls._languages.clear()
                logger.info(f"Language set to: {language_code}")
    
    @classmethod
    def get_current_language(cls) -> str:
        """Get the current language code."""
        return cls._current_language
    
    @classmethod
    def get_available_languages(cls) -> Dict[str, str]:
        """
        Get available languages from the languages directory.
        
        Returns:
            Dictionary mapping language codes to display names
        """
        cls._ensure_languages_dir()
        
        available_languages = {"en": cls.get_text("language.english")}
        
        # Scan for language files
        for language_file in cls._languages_dir.glob("*.json"):
            lang_code = language_file.stem
            if lang_code != "en":  # Skip English as it's already added
                # Try to get language display name from the file
                lang_data = cls._load_language(lang_code)
                display_name = cls._get_nested_value(lang_data, "language.display_name")
                if display_name:
                    available_languages[lang_code] = display_name
                else:
                    # Fallback display name
                    available_languages[lang_code] = lang_code.upper()
        
        return available_languages
    
    @classmethod
    def initialize(cls, language_code: str = "en") -> None:
        """
        Initialize the localization system.
        
        Args:
            language_code: Initial language code to use
        """
        with cls._lock:
            cls._ensure_languages_dir()
            cls.set_language(language_code)
            logger.info(f"Localization system initialized with language: {language_code}")


# Convenience function for getting localized text
def _(key: str, **kwargs) -> str:
    """
    Convenience function to get localized text.
    
    Args:
        key: Dot-separated key for the text
        **kwargs: Format parameters
        
    Returns:
        Localized text
    """
    return LocalizationManager.get_text(key, **kwargs)