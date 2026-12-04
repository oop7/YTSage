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

The download buttons detect the visitor's operating system and use the GitHub
Releases API to link directly to the latest matching installer. If the API is
unavailable, the page falls back to the latest releases page.

To publish the site, set the repository's GitHub Pages source to **GitHub
Actions** under Settings > Pages. The `Deploy website` workflow builds the
site and deploys `website/dist/` when website sources, README translations, or
branding change on `main`. It can also be started manually from the Actions tab.
