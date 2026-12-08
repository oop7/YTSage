import json
import re
import shutil
import textwrap
import unicodedata
from html import escape, unescape
from pathlib import Path
from string import Template
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import markdown


# Public address of the deployed site. GitHub project pages live under /<repo>/.
# Used for canonical links, hreflang, social previews, sitemap.xml and 404.html.
SITE_URL = "https://oop7.github.io/YTSage/"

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

# Newer UI strings; locales that lack one fall back to English.
OPTIONAL_FIELDS = (
    "community_title",
    "community_description",
    "telegram_title",
    "telegram_description",
    "telegram_button",
    "support_title",
    "support_description",
    "support_bank",
    "footer_sponsor",
)

FEATURE_ICONS = [
    # sliders: format selection
    '<path d="M21 4h-7M10 4H3M21 12h-9M8 12H3M21 20h-5M12 20H3M14 2v4M8 10v4M16 18v4"/>',
    # list with play: playlists
    '<path d="M12 12H3M16 6H3M12 18H3"/><path d="m16 12 5 3-5 3z"/>',
    # captions: audio and subtitles
    '<rect width="18" height="14" x="3" y="5" rx="2"/><path d="M7 15h4M15 15h2M7 11h2M13 11h4"/>',
    # toggles: more control
    '<path d="M20 7h-9M14 17H5"/><circle cx="17" cy="17" r="3"/><circle cx="7" cy="7" r="3"/>',
]

THEME_TOGGLE = (
    '<button class="theme-toggle" type="button" data-theme-toggle aria-label="{label}" title="{label}">'
    '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/></svg></button>'
)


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
        section_id = identifier.group(1)
        end = headings[index + 1].start() if index + 1 < len(headings) else len(rendered)
        body = rendered[heading.end() : end]
        subsections = list(
            re.finditer(r'<h3\b(?P<attrs>[^>]*)>(?P<title>.*?)</h3>', body, re.DOTALL)
        )
        sections.append(
            {
                "id": section_id,
                "title": strip_emoji(plain_text(heading.group("title"))),
                "body": body,
                "subsections": subsections,
            }
        )
    return sections


EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\u2600-\u2712\u2715-\u27BF\u2B50\u2B55\u2300-\u23FF"
    "\u20E3\uFE0F\u200D]+\\s*"
)


def strip_emoji(text: str) -> str:
    """Remove emoji (and the space after them) from generated documentation text."""
    return EMOJI.sub("", text)


BACK_TO_TOP = re.compile(
    r'<p[^>]*>\s*<a\b[^>]*href="[^"]*#top"[^>]*>.*?</a>\s*</p>',
    re.IGNORECASE | re.DOTALL,
)


def strip_back_to_top(content: str) -> str:
    """Remove README-specific 'Back to Top' links from documentation pages."""
    return BACK_TO_TOP.sub("", content)


INLINE_FENCE = re.compile(
    r"<code>(?:bash|sh|shell|zsh|console)[ \t]*\n(.*?)</code>", re.DOTALL
)


def fix_inline_fences(content: str) -> str:
    """Turn fenced code blocks that Markdown flattened into inline <code>
    (fences nested in list items without enough indentation) into real blocks."""

    def block(match: re.Match[str]) -> str:
        code = textwrap.dedent(match.group(1)).strip("\n")
        return f'<pre><code class="language-bash">{code}</code></pre>'

    return INLINE_FENCE.sub(block, content)


PAGER_ARROW = (
    '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<path d="{path}"/></svg>'
)


def render_pager(
    pages: list[dict[str, object]], index: int, previous_label: str, next_label: str
) -> str:
    """Previous / next links shown below a documentation page."""
    links = []
    for offset, label, rel, css, path in (
        (-1, previous_label, "prev", "prev", "m15 18-6-6 6-6"),
        (1, next_label, "next", "next", "m9 18 6-6-6-6"),
    ):
        target = index + offset
        if not 0 <= target < len(pages):
            continue
        arrow = PAGER_ARROW.format(path=path)
        title = escape(str(pages[target]["title"]))
        inner = (
            f'{arrow}<span class="docs-pager-text"><span class="docs-pager-label">'
            f'{escape(label)}</span><span class="docs-pager-title">{title}</span></span>'
            if offset < 0
            else f'<span class="docs-pager-text"><span class="docs-pager-label">'
            f'{escape(label)}</span><span class="docs-pager-title">{title}</span></span>{arrow}'
        )
        links.append(
            f'<a class="docs-pager-link docs-pager-{css}" rel="{rel}" '
            f'href="{escape(str(pages[target]["slug"]), quote=True)}.html">{inner}</a>'
        )
    if not links:
        return ""
    return f'<nav class="docs-pager" aria-label="{escape(previous_label)} / {escape(next_label)}">{"".join(links)}</nav>'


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
        if page_slug == "star-history":
            continue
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
                "title": strip_emoji(plain_text(heading.group("title"))),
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


DOCS_CATEGORIES: list[tuple[str, str, tuple[str, ...]]] = [
    ("docs_cat_getting_started", "Getting Started", ("why-ytsage", "features", "installation", "screenshots")),
    ("docs_cat_user_guide", "User Guide", ("usage", "troubleshooting")),
    ("docs_cat_developers", "Developers & Contributing", ("contributing", "ytsage-project-structure")),
    ("docs_cat_project", "Project & Legal", ("sponsor", "acknowledgments", "license", "disclaimer")),
]


def categorize_doc_groups(
    groups: list[dict[str, object]], locale: dict[str, object]
) -> tuple[list[dict[str, object]], dict[str, str]]:
    """Group top-level documentation sections into logical sidebar categories."""
    by_slug = {str(group["slug"]): group for group in groups}
    assigned: set[str] = set()
    categories: list[dict[str, object]] = []
    category_by_slug: dict[str, str] = {}

    for key, default_label, slugs in DOCS_CATEGORIES:
        label = str(locale.get(key, default_label))
        items = []
        for slug in slugs:
            group = by_slug.get(slug)
            if group is None:
                continue
            items.append(group)
            assigned.add(slug)
            category_by_slug[slug] = label
            for child in group["children"]:
                category_by_slug[str(child["slug"])] = label
        if items:
            categories.append({"key": key, "label": label, "groups": items})

    leftover = [group for group in groups if str(group["slug"]) not in assigned]
    if leftover:
        label = str(locale.get("docs_cat_other", "More"))
        for group in leftover:
            category_by_slug[str(group["slug"])] = label
            for child in group["children"]:
                category_by_slug[str(child["slug"])] = label
        categories.append({"key": "docs_cat_other", "label": label, "groups": leftover})

    return categories, category_by_slug


def render_doc_page_links(
    categories: list[dict[str, object]],
    overview_label: str,
    current_page: str | None = None,
) -> str:
    overview_current = ' aria-current="page"' if current_page == "index" else ""
    parts = [
        '<div class="docs-toc-group">'
        f'<ul class="docs-page-list"><li><a href="index.html"{overview_current}>'
        f"{escape(overview_label)}</a></li></ul></div>"
    ]
    for category in categories:
        items = []
        for group in category["groups"]:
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
        parts.append(
            '<div class="docs-toc-group">'
            f'<p class="docs-toc-group-title">{escape(str(category["label"]))}</p>'
            f'<ul class="docs-page-list">{"".join(items)}</ul>'
            "</div>"
        )
    return "".join(parts)


def render_docs_breadcrumbs(
    docs_label: str,
    category_label: str | None,
    page_title: str,
    parent_group: dict[str, object] | None = None,
    is_index: bool = False,
) -> str:
    if is_index:
        return ""
    crumbs = [f'<a href="index.html">{escape(docs_label)}</a>']
    if category_label:
        crumbs.append(f'<span>{escape(category_label)}</span>')
    if parent_group is not None:
        crumbs.append(
            f'<a href="{escape(str(parent_group["slug"]), quote=True)}.html">'
            f'{escape(str(parent_group["title"]))}</a>'
        )
    crumbs.append(f'<span aria-current="page">{escape(page_title)}</span>')
    sep = '<span class="docs-breadcrumbs-sep" aria-hidden="true">/</span>'
    return f'<nav class="docs-breadcrumbs" aria-label="Breadcrumb">{sep.join(crumbs)}</nav>'


def render_docs_overview(
    locale: dict[str, object],
    groups: list[dict[str, object]],
    categories: list[dict[str, object]],
) -> str:
    intro = escape(str(locale.get("docs_overview_intro", locale["description"])))
    sections = []
    for category in categories:
        links = []
        for group in category["groups"]:
            slug = str(group["slug"])
            item = f'<li><a href="{escape(slug, quote=True)}.html">{escape(str(group["title"]))}</a>'
            children = group["children"]
            if children:
                child_links = "".join(
                    f'<li><a href="{escape(str(child["slug"]), quote=True)}.html">'
                    f'{escape(str(child["title"]))}</a></li>'
                    for child in children
                )
                item += f"<ul>{child_links}</ul>"
            links.append(f"{item}</li>")
        sections.append(
            f'<section class="docs-section"><h2>{escape(str(category["label"]))}</h2>'
            f'<ul class="docs-page-list">{"".join(links)}</ul></section>'
        )

    return f'<p class="docs-overview-intro">{intro}</p>{"".join(sections)}'


def enrich_hub_intro(
    content: str, slug: str, locale: dict[str, object]
) -> str:
    """Add a concise overview paragraph to parent hub pages that have no body text."""
    hub_intros = {
        "installation": (
            "docs_installation_intro",
            "Choose the installation method that best fits your setup. Most users should start with the pre-built desktop installer.",
        ),
        "usage": (
            "docs_usage_intro",
            "Step-by-step guides covering everything from basic video downloads to playlists, audio extraction, and advanced options.",
        ),
    }
    if slug not in hub_intros:
        return content
    key, default_text = hub_intros[slug]
    # Check if there is any visible text outside the anchor span.
    if plain_text(content):
        return content
    intro_html = f'<p class="docs-overview-intro">{escape(str(locale.get(key, default_text)))}</p>'
    return f"{content}{intro_html}"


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
        "          <article class=\"feature-item\">\n"
        "            <span class=\"feature-icon\" aria-hidden=\"true\">"
        "<svg class=\"icon\" viewBox=\"0 0 24 24\" focusable=\"false\">"
        f"{FEATURE_ICONS[index]}</svg></span>\n"
        f"            <h3>{escape(title)}</h3>\n"
        f"            <p>{escape(description)}</p>\n"
        "          </article>"
        for index, (title, description) in enumerate(features)
    )


def render_usage_steps(steps: list[list[str]]) -> str:
    if len(steps) != 3 or any(len(step) != 2 for step in steps):
        raise ValueError("Each language must define three usage title/description pairs.")

    return "\n".join(
        "          <article class=\"usage-step\">\n"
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


def page_url(code: str, docs_page: str | None = None) -> str:
    """Absolute URL of a landing page (docs_page=None) or a docs page."""
    base = SITE_URL if code == "en" else f"{SITE_URL}{code}/"
    return base if docs_page is None else f"{base}docs/{docs_page}"


def seo_tags(
    code: str,
    locales: dict[str, dict[str, object]],
    title: str,
    description: str,
    docs_page: str | None = None,
    alternates: bool = True,
) -> str:
    """Canonical, hreflang and social-preview tags for one page."""
    canonical = page_url(code, docs_page)
    image = f"{SITE_URL}assets/og-image.png"
    tags = [f'<link rel="canonical" href="{escape(canonical, quote=True)}">']
    if alternates:
        for other in locales:
            tags.append(
                f'<link rel="alternate" hreflang="{HTML_LANGUAGES[other]}" '
                f'href="{escape(page_url(other, docs_page), quote=True)}">'
            )
        tags.append(
            f'<link rel="alternate" hreflang="x-default" href="{escape(page_url("en", docs_page), quote=True)}">'
        )
    tags += [
        '<meta property="og:type" content="website">',
        '<meta property="og:site_name" content="YTSage">',
        f'<meta property="og:locale" content="{HTML_LANGUAGES[code].replace("-", "_")}">',
        f'<meta property="og:title" content="{escape(title, quote=True)}">',
        f'<meta property="og:description" content="{escape(description, quote=True)}">',
        f'<meta property="og:url" content="{escape(canonical, quote=True)}">',
        f'<meta property="og:image" content="{image}">',
        '<meta name="twitter:card" content="summary_large_image">',
    ]
    return "\n    ".join(tags)


def write_site_files(locales: dict[str, dict[str, object]], docs_pages: dict[str, list[str]]) -> None:
    """sitemap.xml, robots.txt, 404.html and .nojekyll for GitHub Pages."""
    urls = [page_url(code) for code in locales]
    urls += [page_url(code, page) for code in locales for page in docs_pages.get(code, [])]
    entries = "\n".join(f"  <url><loc>{escape(url)}</loc></url>" for url in urls)
    (OUTPUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{entries}\n</urlset>\n",
        encoding="utf-8",
    )
    (OUTPUT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}sitemap.xml\n", encoding="utf-8"
    )
    # Disable Jekyll processing so every generated file is served as-is.
    (OUTPUT / ".nojekyll").write_text("", encoding="utf-8")

    en = locales["en"]
    (OUTPUT / "404.html").write_text(
        Template((ROOT / "404.html").read_text(encoding="utf-8")).substitute(
            site_url=SITE_URL,
            theme_toggle=THEME_TOGGLE.format(label=escape(str(en.get("theme_toggle", "Toggle color theme")), quote=True)),
        ),
        encoding="utf-8",
    )


def main() -> None:
    locales: dict[str, dict[str, object]] = json.loads(
        (ROOT / "translations.json").read_text(encoding="utf-8")
    )
    if set(locales) != set(HTML_LANGUAGES):
        raise ValueError("translations.json must contain exactly the configured 16 languages.")

    # dist/ is fully generated; clearing it drops pages left over from older builds.
    shutil.rmtree(OUTPUT, ignore_errors=True)

    template = Template((ROOT / "index.html").read_text(encoding="utf-8"))
    docs_template = Template((ROOT / "docs.html").read_text(encoding="utf-8"))
    canonical_sections = parse_readme_sections(REPOSITORY / "README.md")
    docs_slugs: dict[str, list[str]] = {}
    for code, locale in locales.items():
        missing = REQUIRED_FIELDS - locale.keys()
        if missing:
            raise ValueError(f"{code} is missing translations: {', '.join(sorted(missing))}")

        prefix = "./" if code == "en" else "../"
        theme_toggle = THEME_TOGGLE.format(
            label=escape(str(locale.get("theme_toggle", "Toggle color theme")), quote=True)
        )
        docs_on_this_page = escape(
            str(locale.get("docs_on_this_page", "On this page")), quote=True
        )
        page_values = {
            key: escape(str(locale[key]), quote=True)
            for key in REQUIRED_FIELDS
            if key not in {"name", "direction"}
        }
        for key in OPTIONAL_FIELDS:
            page_values[key] = escape(str(locale.get(key, locales["en"][key])), quote=True)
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
                "theme_toggle": theme_toggle,
                "seo_tags": seo_tags(
                    code,
                    locales,
                    str(locale["page_title"]),
                    str(locale["description"]),
                ),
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
        categories, category_by_slug = categorize_doc_groups(groups, locale)
        overview_label = str(locale.get("docs_overview_label", "Overview"))
        docs_breadcrumb_label = str(locale.get("nav_docs", "Docs"))
        page_links = render_doc_page_links(categories, overview_label, current_page="index")
        docs_destination = destination / "docs"
        docs_destination.mkdir(parents=True, exist_ok=True)
        search_index = []

        pages = []
        for category in categories:
            for group in category["groups"]:
                pages.append((group, group))
                pages.extend((child, group) for child in group["children"])

        ordered_pages = [page for page, _ in pages]
        for page_index, (page, group) in enumerate(pages):
            slug = str(page["slug"])
            content = strip_back_to_top(strip_emoji(fix_inline_fences(rewrite_readme_urls(
                str(page["content"]),
                readme_path,
                docs_prefix,
                anchor_pages,
                slug,
            ))))
            if page is group:
                content = enrich_hub_intro(content, slug, locale)
                content = add_child_page_links(
                    content, group["children"], str(locale["docs_toc_title"])
                )
            page_title = str(page["title"])
            breadcrumbs = render_docs_breadcrumbs(
                docs_breadcrumb_label,
                category_by_slug.get(slug),
                page_title,
                parent_group=None if page is group else group,
            )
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
                    "docs_breadcrumbs": breadcrumbs,
                    "docs_page_links": render_doc_page_links(categories, overview_label, slug),
                    "docs_content": content,
                    "theme_toggle": theme_toggle,
                    "docs_on_this_page": docs_on_this_page,
                    "docs_pager": render_pager(
                        ordered_pages, page_index,
                        str(locale.get("docs_previous", "Previous")),
                        str(locale.get("docs_next", "Next")),
                    ),
                    "seo_tags": seo_tags(
                        code, locales, page_title, plain_text(content)[:160],
                        f"{slug}.html", alternates=False,
                    ),
                }
            )
            docs_slugs.setdefault(code, []).append(f"{slug}.html")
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

        index_content = render_docs_overview(locale, groups, categories)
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
                "docs_breadcrumbs": "",
                "docs_page_links": page_links,
                "docs_content": index_content,
                "theme_toggle": theme_toggle,
                "docs_on_this_page": docs_on_this_page,
                "docs_pager": "",
                "seo_tags": seo_tags(
                    code, locales, str(locale["docs_page_title"]),
                    str(locale["description"]), "index.html",
                ),
            }
        )
        docs_slugs.setdefault(code, []).append("index.html")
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
    shutil.copy2(ROOT / "theme.js", OUTPUT / "theme.js")
    shutil.copy2(ROOT / "docs-outline.js", OUTPUT / "docs-outline.js")
    shutil.copy2(ROOT / "docs-search.js", OUTPUT / "docs-search.js")
    shutil.copy2(ROOT / "copy-code.js", OUTPUT / "copy-code.js")
    shutil.copytree(ROOT / "assets", OUTPUT / "assets", dirs_exist_ok=True)
    shutil.copytree(
        REPOSITORY / "branding",
        OUTPUT / "docs-assets" / "branding",
        dirs_exist_ok=True,
    )
    write_site_files(locales, docs_slugs)
    print(f"Generated {len(locales)} localized landing pages and docs pages in {OUTPUT}")


if __name__ == "__main__":
    main()
