# YTSage website

The site is a static, multilingual landing page and documentation site. Landing
page text is maintained in `translations.json`; `build.py` creates one page per
language in `dist/`. The landing page includes Python/PyPI and Docker install
options with copyable commands. Documentation pages are generated as separate
topics from `README.md` and the matching files in `readme-translations/`; code
blocks have copy buttons, and search runs in the browser without a backend.

Install the documentation renderer and build with the repository virtual
environment:

```bash
.venv/bin/python -m pip install -r website/requirements.txt
source .venv/bin/activate
cd website
python build.py
```

## Design

The site follows the visitor's light or dark preference and has a header toggle
(the choice is kept in `localStorage` under `ytsage-theme`). All colors are
tokens at the top of `styles.css`. It uses the system font stack, so there are
no font downloads, and the only third-party request is the GitHub Releases API.
Platform and install-method icons are CSS masks of the files in `assets/`, so
they follow the theme color.

`SITE_URL` in `build.py` must match the deployed address. It feeds canonical and
`hreflang` links, social preview tags, `sitemap.xml`, `robots.txt` and
`404.html`. `build.py` also clears `dist/` before each build and writes a
`.nojekyll` file. The social preview image is `assets/og-image.png` (1200x630).
New UI strings (`theme_toggle`, `docs_on_this_page`) are optional in
`translations.json` and fall back to English.

The download buttons detect the visitor's operating system and use the GitHub
Releases API to link directly to the latest matching installer. If the API is
unavailable, the page falls back to the latest releases page.

To publish the site, set the repository's GitHub Pages source to **GitHub
Actions** under Settings > Pages. The `Deploy website` workflow builds the
site and deploys `website/dist/` when website sources, README translations, or
branding change on `main`. It can also be started manually from the Actions tab.
