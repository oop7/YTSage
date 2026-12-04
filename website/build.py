import json
import re
import shutil
import unicodedata
from html import escape, unescape
from pathlib import Path
from string import Template
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import markdown


ROOT = Path(__file__).parent
REPOSITORY = ROOT.parent.resolve()
OUTPUT = ROOT / "dist"
RTL_LANGUAGES = {"ar", "fa"}
HTML_LANGUAGES = {
    "en": "en",
    "ar": "ar",
    "de": "de",
    "es": "es",
    "fr": "fr",
    "hi": "hi-IN",
    "id": "id",
    "it": "it",
    "ja": "ja",
    "ko": "ko-KR",
    "pl": "pl",
    "pt": "pt-BR",
    "ru": "ru",
    "tr": "tr",
    "zh": "zh-CN",
    "fa": "fa",
}
REQUIRED_FIELDS = {
    "name",
    "direction",
    "skip_to_content",
    "main_navigation",
    "choose_language",
    "nav_features",
    "nav_usage",
    "nav_download",
    "nav_docs",
    "docs_page_title",
    "docs_home",
    "docs_search_label",
    "docs_search_placeholder",
    "docs_toc_title",
    "docs_no_results",
    "docs_source_label",
    "docs_search_failed",
    "copy_code",
    "copied_code",
    "copy_failed",
    "other_install_options",
    "pypi_option_title",
    "python_requirement",
    "docker_option_title",
    "docker_option_description",
    "page_title",
    "description",
    "hero_eyebrow",
    "hero_title",
    "hero_description",
    "get_ytsage",
    "view_github",
    "platforms",
    "screenshot_alt",
    "features_eyebrow",
    "features_title",
    "features_description",
    "usage_eyebrow",
    "usage_title",
    "usage_description",
    "usage_steps",
    "download_description",
    "download_button",
    "footer_tagline",
    "footer_source",
    "footer_issue",
}


def prepare_readme(source_path: Path) -> str:
    lines = source_path.read_text(encoding="utf-8").splitlines()
    first_section = next(
        (index for index, line in enumerate(lines) if line.startswith("## ")),
        None,
    )
    if first_section is None:
        raise ValueError(f"{source_path} has no top-level documentation sections.")

    start = first_section
    if start and re.fullmatch(r'\s*<a id="[^"]+"></a>\s*', lines[start - 1]):
        start -= 1

    prepared = []
    pending_anchor = None
    for line in lines[start:]:
        anchor = re.fullmatch(r'\s*<a id="([^"]+)"></a>\s*', line)
        if anchor:
            pending_anchor = anchor.group(1)
            continue
        if pending_anchor and line.startswith("## "):
            line = f"{line} {{#{pending_anchor}}}"
            pending_anchor = None
        prepared.append(line)

    content = "\n".join(prepared)

    def summary_heading(match: re.Match[str]) -> str:
        title = re.sub(r"<[^>]+>", "", match.group(1)).strip()
        return f"\n### {title} {{ .readme-summary }}\n"

    content = re.sub(
        r"<summary\b[^>]*>(.*?)</summary>",
        summary_heading,
        content,
        flags=re.IGNORECASE | re.DOTALL,
    )
    content = re.sub(r"</?details\b[^>]*>", "", content, flags=re.IGNORECASE)
    return re.sub(r"</?div\b[^>]*>", "", content, flags=re.IGNORECASE)


def plain_text(content: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", content))).strip()


def parse_readme_sections(source_path: Path) -> list[dict[str, object]]:
    converter = markdown.Markdown(extensions=["extra", "toc"])
    rendered = converter.convert(prepare_readme(source_path))
    rendered = re.sub(
        r"<h2\b[^>]*>Star History</h2>.*?(?=<h2\b|$)",
        "",
        rendered,
        flags=re.DOTALL,
    )
    headings = list(
        re.finditer(r'<h2\b(?P<attrs>[^>]*)>(?P<title>.*?)</h2>', rendered, re.DOTALL)
    )
    if not headings:
        raise ValueError(f"{source_path} did not render any documentation sections.")

    sections = []
    for index, heading in enumerate(headings):
        attrs = heading.group("attrs")
        identifier = re.search(r'\bid="([^"]+)"', attrs)
        if identifier is None:
            raise ValueError(f"Documentation heading in {source_path} has no id.")
        end = headings[index + 1].start() if index + 1 < len(headings) else len(rendered)
        body = rendered[heading.end() : end]
        subsections = list(
            re.finditer(r'<h3\b(?P<attrs>[^>]*)>(?P<title>.*?)</h3>', body, re.DOTALL)
        )
        sections.append(
            {
                "id": identifier.group(1),
                "title": plain_text(heading.group("title")),
                "body": body,
                "subsections": subsections,
            }
        )
    return sections


def safe_slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_slug = normalized.encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9-]+", "-", ascii_slug)
    return re.sub(r"-+", "-", slug).strip("-") or "topic"


def rewrite_readme_urls(
    content: str,
    source_path: Path,
    asset_prefix: str,
    anchor_pages: dict[str, str],
    current_page: str,
) -> str:
    def rewrite(match: re.Match[str]) -> str:
        attribute, url = match.groups()
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc:
            return match.group(0)

        if attribute == "href" and not parsed.path and parsed.fragment:
            fragment = unquote(parsed.fragment)
            target_fragment = fragment if fragment in anchor_pages else safe_slug(fragment)
            target_page = anchor_pages.get(fragment) or anchor_pages.get(target_fragment)
            if target_page and (
                target_page != current_page or target_fragment != fragment
            ):
                target = f"{target_page}.html#{quote(target_fragment, safe='-_')}"
                return f'{attribute}="{escape(target, quote=True)}"'
            return match.group(0)

        if not parsed.path:
            return match.group(0)

        target = (source_path.parent / unquote(parsed.path)).resolve()
        try:
            relative_path = target.relative_to(REPOSITORY).as_posix()
        except ValueError:
            return match.group(0)

        encoded_path = quote(relative_path, safe="/")
        if (
            attribute == "src"
            and relative_path.startswith("branding/")
            and target.is_file()
        ):
            rewritten = f"{asset_prefix}docs-assets/{encoded_path}"
        else:
            target_type = "tree" if target.is_dir() else "blob"
            rewritten = (
                f"https://github.com/oop7/YTSage/{target_type}/main/{encoded_path}"
            )
            rewritten = urlunsplit(
                ("https", "github.com", urlsplit(rewritten).path, parsed.query, parsed.fragment)
            )
        return f'{attribute}="{escape(rewritten, quote=True)}"'

    return re.sub(r'\b(href|src)="([^"]+)"', rewrite, content)


def assign_doc_pages(
    localized_sections: list[dict[str, object]],
    canonical_sections: list[dict[str, object]],
) -> tuple[list[dict[str, object]], dict[str, str]]:
    if len(localized_sections) != len(canonical_sections):
        raise ValueError("Translated READMEs must have the same top-level sections as README.md.")

    groups = []
    anchor_pages = {"top": "index"}
    for index, (localized, canonical) in enumerate(
        zip(localized_sections, canonical_sections, strict=True)
    ):
        page_slug = safe_slug(str(canonical["id"]))
        all_subsections = localized["subsections"]
        canonical_subsections = canonical["subsections"]
        section_id = str(canonical["id"])
        if section_id == "installation":
            selected = [
                match
                for match in all_subsections
                if "readme-summary" not in match.group("attrs")
            ]
            canonical_selected = [
                match
                for match in canonical_subsections
                if "readme-summary" not in match.group("attrs")
            ]
        elif section_id == "usage":
            selected = all_subsections
            canonical_selected = []
        else:
            selected = []
            canonical_selected = []

        if section_id == "installation" and len(selected) != len(canonical_selected):
            raise ValueError(
                f"Translated README section {localized['title']!r} has a different "
                "number of subsections than README.md."
            )

        body = str(localized["body"])
        section_page: dict[str, object] = {
            "slug": page_slug,
            "title": localized["title"],
            "content": "",
            "children": [],
        }
        anchor_pages[str(localized["id"])] = page_slug
        if selected:
            parent_body = body[: selected[0].start()]
        else:
            parent_body = body
        section_page["content"] = (
            f'<span class="docs-anchor" id="{escape(str(localized["id"]), quote=True)}"></span>'
            f"{parent_body}"
        )
        for heading_match in re.finditer(r'<h[3-6]\b[^>]*\bid="([^"]+)"', parent_body):
            anchor_pages[heading_match.group(1)] = page_slug

        children = []
        for child_index, heading in enumerate(selected):
            localized_id = re.search(r'\bid="([^"]+)"', heading.group("attrs"))
            if localized_id is None:
                raise ValueError("Documentation subsection headings must have generated ids.")
            if section_id == "installation":
                canonical_id = re.search(
                    r'\bid="([^"]+)"',
                    canonical_selected[child_index].group("attrs"),
                )
                if canonical_id is None:
                    raise ValueError("Canonical installation headings must have generated ids.")
                child_slug = f"{page_slug}-{safe_slug(canonical_id.group(1))}"
            else:
                child_slug = (
                    f"{page_slug}-{child_index + 1:02d}-"
                    f"{safe_slug(localized_id.group(1))}"
                )
            child_end = selected[child_index + 1].start() if child_index + 1 < len(selected) else len(body)
            child_body = body[heading.end() : child_end]
            child_page = {
                "slug": child_slug,
                "title": plain_text(heading.group("title")),
                "content": (
                    f'<span class="docs-anchor" id="{escape(localized_id.group(1), quote=True)}"></span>'
                    f"{child_body}"
                ),
                "children": [],
            }
            children.append(child_page)
            anchor_pages[localized_id.group(1)] = child_slug
            for child_heading in re.finditer(
                r'<h[3-6]\b[^>]*\bid="([^"]+)"', child_body
            ):
                anchor_pages[child_heading.group(1)] = child_slug

        section_page["children"] = children
        groups.append(section_page)
    return groups, anchor_pages


def render_doc_page_links(
    groups: list[dict[str, object]], current_page: str | None = None
) -> str:
    items = []
    for group in groups:
        slug = str(group["slug"])
        current = ' aria-current="page"' if slug == current_page else ""
        item = (
            f'<li><a href="{escape(slug, quote=True)}.html"{current}>'
            f'{escape(str(group["title"]))}</a>'
        )
        children = group["children"]
        if children:
            child_items = []
            for child in children:
                child_slug = str(child["slug"])
                child_current = (
                    ' aria-current="page"' if child_slug == current_page else ""
                )
                child_items.append(
                    f'<li><a href="{escape(child_slug, quote=True)}.html"{child_current}>'
                    f'{escape(str(child["title"]))}</a></li>'
                )
            item += f"<ul>{''.join(child_items)}</ul>"
        items.append(f"{item}</li>")
    return f'<ul class="docs-page-list">{"".join(items)}</ul>'


def add_child_page_links(
    content: str, children: list[dict[str, object]], docs_pages_label: str
) -> str:
    if not children:
        return content
    links = "".join(
        f'<li><a href="{escape(str(child["slug"]), quote=True)}.html">'
        f'{escape(str(child["title"]))}</a></li>'
        for child in children
    )
    return (
        f"{content}<nav class=\"docs-topic-links\" aria-label=\""
        f'{escape(docs_pages_label, quote=True)}"><ul>{links}</ul></nav>'
    )


def search_text(content: str) -> str:
    return plain_text(re.sub(r"<[^>]+>", " ", content))


def render_feature_items(features: list[list[str]]) -> str:
    if len(features) != 4 or any(len(feature) != 2 for feature in features):
        raise ValueError("Each language must define four feature title/description pairs.")

    return "\n".join(
        "            <article class=\"feature-item\">\n"
        f"              <span class=\"feature-index\">{index:02d}</span>\n"
        f"              <h3>{escape(title)}</h3>\n"
        f"              <p>{escape(description)}</p>\n"
        "            </article>"
        for index, (title, description) in enumerate(features, start=1)
    )


def render_usage_steps(steps: list[list[str]]) -> str:
    if len(steps) != 3 or any(len(step) != 2 for step in steps):
        raise ValueError("Each language must define three usage title/description pairs.")

    return "\n".join(
        "            <article class=\"usage-step\">\n"
        f"              <span class=\"usage-step-number\">{index:02d}</span>\n"
        f"              <h3>{escape(title)}</h3>\n"
        f"              <p>{escape(description)}</p>\n"
        "            </article>"
        for index, (title, description) in enumerate(steps, start=1)
    )


def render_language_options(
    current: str, locales: dict[str, dict[str, object]], prefix: str
) -> str:
    options = []
    for code, locale in locales.items():
        target = f"{prefix}{code}/index.html" if code != "en" else f"{prefix}index.html"
        current_attribute = ' aria-current="page"' if code == current else ""
        options.append(
            f'<a href="{escape(target, quote=True)}"{current_attribute}>'
            f'{escape(str(locale["name"]))}</a>'
        )
    return "\n              ".join(options)


def render_docs_language_options(
    current: str, locales: dict[str, dict[str, object]]
) -> str:
    options = []
    for code, locale in locales.items():
        if code == current:
            target = "./index.html"
        elif current == "en":
            target = f"../{code}/docs/index.html"
        elif code == "en":
            target = "../../docs/index.html"
        else:
            target = f"../../{code}/docs/index.html"
        current_attribute = ' aria-current="page"' if code == current else ""
        options.append(
            f'<a href="{escape(target, quote=True)}"{current_attribute}>'
            f'{escape(str(locale["name"]))}</a>'
        )
    return "\n              ".join(options)


def main() -> None:
    locales: dict[str, dict[str, object]] = json.loads(
        (ROOT / "translations.json").read_text(encoding="utf-8")
    )
    if set(locales) != set(HTML_LANGUAGES):
        raise ValueError("translations.json must contain exactly the configured 16 languages.")

    template = Template((ROOT / "index.html").read_text(encoding="utf-8"))
    docs_template = Template((ROOT / "docs.html").read_text(encoding="utf-8"))
    canonical_sections = parse_readme_sections(REPOSITORY / "README.md")
    for code, locale in locales.items():
        missing = REQUIRED_FIELDS - locale.keys()
        if missing:
            raise ValueError(f"{code} is missing translations: {', '.join(sorted(missing))}")

        prefix = "./" if code == "en" else "../"
        page_values = {
            key: escape(str(locale[key]), quote=True)
            for key in REQUIRED_FIELDS
            if key not in {"name", "direction"}
        }
        page_values.update(
            {
                "locale": HTML_LANGUAGES[code],
                "direction": "rtl" if code in RTL_LANGUAGES else "ltr",
                "asset_prefix": prefix,
                "language_code": code.upper(),
                "language_options": render_language_options(code, locales, prefix),
                "feature_items": render_feature_items(locale["features"]),
                "usage_steps": render_usage_steps(locale["usage_steps"]),
                "docs_href": "./docs/index.html",
            }
        )

        destination = OUTPUT if code == "en" else OUTPUT / code
        destination.mkdir(parents=True, exist_ok=True)
        (destination / "index.html").write_text(
            template.substitute(page_values), encoding="utf-8"
        )

        docs_prefix = "../" if code == "en" else "../../"
        readme_path = (
            REPOSITORY / "README.md"
            if code == "en"
            else REPOSITORY / "readme-translations" / f"README.{code}.md"
        )
        localized_sections = (
            canonical_sections if code == "en" else parse_readme_sections(readme_path)
        )
        groups, anchor_pages = assign_doc_pages(localized_sections, canonical_sections)
        page_links = render_doc_page_links(groups)
        docs_destination = destination / "docs"
        docs_destination.mkdir(parents=True, exist_ok=True)
        search_index = []

        pages = []
        for group in groups:
            pages.append((group, group))
            pages.extend((child, group) for child in group["children"])

        for page, group in pages:
            slug = str(page["slug"])
            content = rewrite_readme_urls(
                str(page["content"]),
                readme_path,
                docs_prefix,
                anchor_pages,
                slug,
            )
            if page is group:
                content = add_child_page_links(
                    content, group["children"], str(locale["docs_toc_title"])
                )
            page_title = str(page["title"])
            docs_values = {
                key: escape(str(locale[key]), quote=True)
                for key in (
                    "docs_home",
                    "docs_search_label",
                    "docs_search_placeholder",
                    "docs_toc_title",
                    "docs_no_results",
                    "docs_search_failed",
                    "docs_source_label",
                    "main_navigation",
                    "choose_language",
                    "copy_code",
                    "copied_code",
                    "copy_failed",
                )
            }
            docs_values.update(
                {
                    "locale": HTML_LANGUAGES[code],
                    "direction": "rtl" if code in RTL_LANGUAGES else "ltr",
                    "language_code": code.upper(),
                    "asset_prefix": docs_prefix,
                    "home_href": "../index.html",
                    "readme_href": (
                        "https://github.com/oop7/YTSage/blob/main/"
                        f"{quote(readme_path.relative_to(REPOSITORY).as_posix(), safe='/')}"
                    ),
                    "docs_language_options": render_docs_language_options(code, locales),
                    "page_title": escape(page_title, quote=True),
                    "docs_page_links": render_doc_page_links(groups, slug),
                    "docs_content": content,
                }
            )
            (docs_destination / f"{slug}.html").write_text(
                docs_template.substitute(docs_values), encoding="utf-8"
            )
            search_index.append(
                {
                    "title": page_title,
                    "href": f"{slug}.html",
                    "text": search_text(content),
                }
            )

        index_content = (
            f'<section class="docs-section"><h2>'
            f'{escape(str(locale["docs_toc_title"]))}</h2>{page_links}</section>'
        )
        index_values = {
            key: escape(str(locale[key]), quote=True)
            for key in (
                "docs_home",
                "docs_search_label",
                "docs_search_placeholder",
                "docs_toc_title",
                "docs_no_results",
                "docs_search_failed",
                "docs_source_label",
                "main_navigation",
                "choose_language",
                "copy_code",
                "copied_code",
                "copy_failed",
            )
        }
        index_values.update(
            {
                "locale": HTML_LANGUAGES[code],
                "direction": "rtl" if code in RTL_LANGUAGES else "ltr",
                "language_code": code.upper(),
                "asset_prefix": docs_prefix,
                "home_href": "../index.html",
                "readme_href": (
                    "https://github.com/oop7/YTSage/blob/main/"
                    f"{quote(readme_path.relative_to(REPOSITORY).as_posix(), safe='/')}"
                ),
                "docs_language_options": render_docs_language_options(code, locales),
                "page_title": escape(str(locale["docs_page_title"]), quote=True),
                "docs_page_links": page_links,
                "docs_content": index_content,
            }
        )
        (docs_destination / "index.html").write_text(
            docs_template.substitute(index_values), encoding="utf-8"
        )
        search_index.append(
            {
                "title": str(locale["docs_page_title"]),
                "href": "index.html",
                "text": plain_text(index_content),
            }
        )
        (docs_destination / "search-index.json").write_text(
            json.dumps(search_index, ensure_ascii=False),
            encoding="utf-8",
        )

    shutil.copy2(ROOT / "styles.css", OUTPUT / "styles.css")
    shutil.copy2(ROOT / "downloads.js", OUTPUT / "downloads.js")
    shutil.copy2(ROOT / "scroll-animations.js", OUTPUT / "scroll-animations.js")
    shutil.copy2(ROOT / "docs-search.js", OUTPUT / "docs-search.js")
    shutil.copy2(ROOT / "copy-code.js", OUTPUT / "copy-code.js")
    shutil.copytree(ROOT / "assets", OUTPUT / "assets", dirs_exist_ok=True)
    shutil.copytree(
        REPOSITORY / "branding",
        OUTPUT / "docs-assets" / "branding",
        dirs_exist_ok=True,
    )
    print(f"Generated {len(locales)} localized landing pages and docs pages in {OUTPUT}")


if __name__ == "__main__":
    main()
