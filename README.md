# CCAF study library

Study site for **Claude Certified Architect — Foundations**, served at
[manzill-surolia.github.io/CCAF](https://manzill-surolia.github.io/CCAF/). The homepage and the other exams have their
own repos: [Climb-to-be-certified](https://github.com/manzill-surolia/Climb-to-be-certified),
[AZ-305](https://github.com/manzill-surolia/AZ-305), [AZ-700](https://github.com/manzill-surolia/AZ-700).

## What's on the site

| URL | What it is | Source |
| --- | --- | --- |
| `/CCAF/` | The library: exam tasks merged with the course guide | `src/ccaf/` (+ `src/ccaf/course/`) |
| `/CCAF/<scenario title>/live-example1` … `6` | Runnable code for the exam's 6 scenarios: read it, run it in the browser, download it | `src/ccaf-live/scenarios/` |
| `/CCAF/<domain name>/live-domain1` … `5` | Each exam domain as one runnable project, one program per task statement (and a page per task) | `src/ccaf-live/domains/` |
| `/CCAF/<exercise title>/exercise1` … `4` | Runnable code for the exam's 4 hands-on exercises | `src/ccaf-live/exercises/` |

Page URLs follow one pattern, shared by every exam and written up in [URLS.md](URLS.md):
`/<EXAM>/<page-name>/<label><number>` (domain items: `/<EXAM>/<family>/<page-name>/<label><number>`),
all lowercase after the exam code, with no `.html`.

| Page | Example |
| --- | --- |
| Task statement | `/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a` |
| Scenario: opens its code page | `/CCAF/customer-support-resolution-agent/live-example1` |
| Practice assessment (Architect) | `/CCAF/full-syllabus/assessment1` |
| Practice assessment (Associate) | `/CCAF/associate/assessment1` |
| Final Cheat Sheet | `/CCAF/final-cheat-sheet` |

The rules are code in `src/sitekit.py`, the same file in every exam repo. A page has only its current address.

### Tasks + course in one library

- Scenarios and task statements have no text page of their own: each task's `…/task<X><letter>` is its own code page
  (its domain's project showing only that task, written by `src/ccaf-live/build_live.py`), and a scenario's menu entry
  opens `live-example<N>`.
- A domain's project has a `course/` folder: the sample files of the course-guide lectures on its tasks, shown in the
  tree on the domain's and each task's code page.
- `src/ccaf/content/course-map.json` decides, per lecture, which task it goes under and whether its samples are used.
  A lecture the task already covers as well or better is left out. The build fails if a lecture is missing from the map.
- Lectures that fit no task statement are not shown. The CCAF home shows the exam's format and domain weights from the
  course guide's overview.
- The CCAF menu is Scenarios, the task statements by domain, Exercises, Practice Assessments (CCAF-Architect, then CCAF-Associate), then the Final Cheat
  Sheet; nothing else.

## Build and preview

Python 3.12+. CCAF reads its workbooks with `openpyxl`; the live examples validate with `jsonschema`.

```bash
pip install openpyxl==3.1.5 jsonschema==4.26.0
python build.py            # build everything into _site/ and check every link
python build.py --strict   # also fail on any builder warning (CI runs this)
python serve.py            # preview at http://localhost:8000/CCAF/ (serves extensionless addresses like Pages does)
```

`build.py` runs `src/ccaf/build_site.py` and `src/ccaf-live/build_live.py`, copies the results into `_site/CCAF/`, then checks
that every internal link and `#anchor` resolves, no link uses `pages/`, `.html` or an old flat address, and no
page has an AI key baked in. The library's own notes are in `src/ccaf/CLAUDE.md`.

## Live examples and exercises

`src/ccaf-live/` holds one complete project for each of the exam's 6 scenarios (`scenarios/1` … `6`) and 4 hands-on
exercises (`exercises/1` … `4`), with 56 programs in all. A scenario's menu entry opens its live example, and the
Exercises group lists the exercises.
In the same format it holds the task statements as code. The Task entries of the CCAF left menu and home page open
these pages. The workbooks' questions are in the practice assessments:

- `domains/N`: exam domain N as one project with one program per task statement (30 in all), on one page
  (`live-domain<N>`) and one page per task at its task address. The right pane has the task statement's text and how
  the project works, each step a link to its lines.
- `workbook.py` reads the CCAF task workbook, and the build checks every quoted heading against it.
  `python workbook.py task 1.5` prints a sheet for an author.

For all three kinds:

- Each folder has a `pages.json` (key files and exam tasks per program) and a `repo/`: real folders with a README each,
  an exam header on every key file, and tests. Readers see it, run it and download it. `briefs.json` has the exam's own texts, word for word.
- `live.html` is the page. Left: the project's folders. Middle: the project's README until a file is opened, then its code. Right: the exam's text, one
  numbered point per sentence and nothing else, whose words or steps open the code that does them; or the terminal. One is open, the other is a slim bar, and a click on a bar swaps them. **Run** opens the terminal and executes the open file's program in the visitor's browser (Pyodide, from jsDelivr) with scripted Claude replies, so it needs no key.
- On a laptop the same files run with `python -m folder.module`, and with real Claude with `--live`: copy `.env.example` to `.env` and put
  your key after `ANTHROPIC_API_KEY=`. `.env` is git-ignored; never add one here.
- `build_live.py` (run by `build.py`) runs every program and every project's tests, saves the output into the page as the fallback, and fails on
  a crash, a `FAIL` line, a `# Step n:` with no output or no explaining comment (`# ...`, printed by `explain.py`) in the run, a folder with no README, a missing exam header, or anything that looks like a key. `python build_live.py --only scenarios/1` (or `domains/1`) checks one folder.
- `common/` holds the files every `repo/` shares; change them there, then run `python build_live.py --sync`.
- `AUTHORING.md` has the rules for writing a page.

## Publishing

`.github/workflows/pages.yml` builds the site and deploys `_site/CCAF/` on every push to `main`.

- In this repository: **Settings → Pages → Build and deployment → Source = GitHub Actions**, no custom domain.
- GitHub Pages serves the repo at `/<repo name>/`, so the repo must stay named `CCAF`: every link starts with `/CCAF/`.
- `src/` is never published; only the built `_site/CCAF/` is. The CCAF exam guide PDF is not in this repository.
