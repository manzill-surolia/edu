# AI Education

Website for **AI Education**, served at [edu.manzill.com](https://edu.manzill.com).

- **Institute:** AI Manzill [AI Education Institute]
- **Address:** 20, Navdurga Colony, Malviya Nagar, Jaipur, Rajasthan, India
- **Phone:** 0141 6655323

## What's on the site

| URL | What it is | Source |
| --- | --- | --- |
| `/` | The institute homepage (nav: CCAF · AZ-305 · AZ-700) | `index.html` |
| `/CCAF/` | Claude Certified Architect — Foundations: exam-task library merged with the course guide | `src/ccaf/` (+ `src/ccaf/course/`) |
| `/AZ-305/` | AZ-305 Azure architect design study library | `src/az-305/` |
| `/AZ-700/` | AZ-700 Azure networking study guide | `src/az-700/` |

Page URLs are short and have no `.html`: `/CCAF/task-3b` is Task 3.2 (the minor number
becomes a letter), `/CCAF/scenario-1`, `/AZ-305/found-1`, `/AZ-700/assessment-2`.
The rule lives in `src/sitekit.py` and every builder uses it.

The libraries were moved here from the `CCAF`, `CCAF-2`, `AZ-305` and `AZ-700` repositories
(snapshot of 2026-12-12). Those repositories and their github.io sites were left unchanged.

### CCAF: tasks + course in one library

- Each exam task page (`/CCAF/task-1a` … `task-5f`) shows the workbook content first, then
  **From the course**: the course-guide lectures on the same topic, with their description,
  flow and sample code.
- `src/ccaf/content/course-map.json` decides, per lecture, which task page it goes on and which
  parts are shown. A lecture the task page already covers as well or better is left out.
  The build fails if a lecture is missing from the map.
- Lectures that fit no task statement are on `/CCAF/course-extras` ("More from the course").
- `/CCAF/syllabus` is the course's topic checklist (in the library's domain numbering),
  `/CCAF/lectures` finds where any course lecture now lives, and the CCAF home shows the
  exam's format and domain weights.
- `src/ccaf/content/course-merge-review.md` lists the decisions and the issues the review found.

## Build and preview

Python 3.12+. CCAF reads its workbooks with `openpyxl`.

```bash
pip install openpyxl==3.1.5
python build.py            # build everything into _site/ and check every link
python build.py --strict   # also fail on any builder warning (CI runs this)
python serve.py            # preview at http://localhost:8000/ (serves /CCAF/task-3b like Pages does)
```

`build.py` runs each library's `build_site.py`, copies the results into `_site/`, then checks
that every internal link and `#anchor` resolves, no link still uses `pages/` or `.html`, and no
page has an AI key baked in. Each library's own notes are in its `CLAUDE.md`.

## Publishing

`.github/workflows/pages.yml` builds and deploys `_site/` on every push to `main`.

- In this repository: **Settings → Pages → Build and deployment → Source = GitHub Actions**.
- Custom domain: `edu.manzill.com` (Settings → Pages → Custom domain), with a DNS **CNAME**
  record `edu` → `manzill-surolia.github.io`, and **Enforce HTTPS** ticked.
- `src/` is never published; only the built `_site/` is. The CCAF exam guide PDF is not in
  this repository.
