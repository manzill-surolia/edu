# CLAUDE.md

edu.manzill.com: the institute homepage (`index.html`) plus one study library per exam
(`src/ccaf`, `src/az-305`, `src/az-700`) and the CCAF live code (`src/ccaf-code`, `src/ccaf-live`), built into `_site/` by `python build.py --strict`
and deployed by `.github/workflows/pages.yml`. See README.md.

- **URLs:** every page address follows `URLS.md` (`/<EXAM>/<page-name>/<label><number>`, domain items and foundations under their family,
  e.g. `/AZ-700/application-delivery-services/azure-front-door/skill3c`). The rules are code in `src/sitekit.py`;
  change both together. Never break a published address: add it to `sitekit.aliases` so it
  gets a redirect page.
- **Live examples and exercises** (`src/ccaf-live`): read its `AUTHORING.md` before changing a page; `python build_live.py --only scenarios/1` checks one.
- **New exam:** follow "Adding a new exam" in `URLS.md`.
- **Checks:** `python build.py --strict` must pass (links, anchors, old addresses, no baked-in
  AI key). Preview with `python serve.py`.
- **Never publish** the CCAF exam guide PDF or any page with a baked-in API key.
