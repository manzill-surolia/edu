# AI Education

Website for **AI Education**, served at [edu.manzill.com](https://edu.manzill.com).

- **Institute:** AI Manzill [AI Education Institute]
- **Address:** 20, Navdurga Colony, Malviya Nagar, Jaipur, Rajasthan, India
- **Phone:** 0141 6655323

## What's on the site

| URL | What it is | Source |
| --- | --- | --- |
| `/` | The homepage: three panes, no header bar: left empty, the middle the three libraries as a rising staircase (CCAF · AZ-305 · AZ-700), the right the "Singularity Rubric" animation (an arrow climbs Bloom's levels into a singularity) | `index.html` |
| `/CCAF/` | Claude Certified Architect — Foundations: exam-task library merged with the course guide | `src/ccaf/` (+ `src/ccaf/course/`) |
| `/AZ-305/` | AZ-305 Azure architect design study library | `src/az-305/` |
| `/AZ-700/` | AZ-700 Azure networking study guide | `src/az-700/` |
| `/ccaf-code` | CCAF Code Explorer: every syllabus topic as a worked example, in three panes (repo tree · code · syllabus) | `src/ccaf-code/` |
| `/CCAF/<scenario title>/live-example1` … `6` | Runnable code for the exam's 6 scenarios: read it, run it in the browser, download it | `src/ccaf-live/scenarios/` |
| `/CCAF/<scenario title>/live-case-studies1` … `6` | Each scenario's case studies, one runnable project per case study, in one tree | `src/ccaf-live/cases/` |
| `/CCAF/<domain name>/live-domain1` … `5` | Each exam domain as one runnable project, one program per task statement | `src/ccaf-live/domains/` |
| `/CCAF/<exercise title>/exercise1` … `4` | Runnable code for the exam's 4 hands-on exercises | `src/ccaf-live/exercises/` |

Page URLs follow one pattern, written up in [URLS.md](URLS.md) (follow it for any new exam):
`/<EXAM>/<page-name>/<label><number>` (domain items and foundations: `/<EXAM>/<family>/<page-name>/<label><number>`),
all lowercase after the exam code, with no `.html`.

| Page | Example |
| --- | --- |
| Domain item | `/AZ-700/application-delivery-services/azure-front-door/skill3c`, `/AZ-305/business-continuity/backup-and-disaster-recovery/domain3a`, `/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a` |
| Foundations (AZ-305) | `/AZ-305/foundations/microsoft-cloud-adoption-framework/foundation5` |
| Case study | `/AZ-700/adventure-works-global-branches-with-virtual-wan/case-study5`, `/CCAF/customer-support-resolution-agent/scenario1` |
| Workflow, cheat sheet, assessment | `/AZ-700/build-a-hub-spoke-network/workflow1`, `/AZ-700/core-networking-infrastructure/cheat-sheet1`, `/AZ-700/hub-spoke-hybrid-private-paas-virtual-wan-troubleshooting/assessment4` |
| Mindmap, CCAF course guide | `/<EXAM>/mindmap`, `/CCAF/course/extras`, `/topics`, `/lectures` |

The rules are code in `src/sitekit.py`. Every earlier address (`/CCAF/task-3b`, `/CCAF/task/3b`,
`/AZ-700/skill/1a`, `/AZ-700/azure-front-door/d3/3c`, `/AZ-305/foundation/5`, `/AZ-700/case-study/5`, `/AZ-700/practice-exam/assessment4`, `/AZ-305/logging-and-monitoring/domain1a`,
the github.io form `/CCAF/pages/task-3-2.html`) still lands on the page, keeping any `#anchor`.

The libraries were moved here from the `CCAF`, `CCAF-2`, `AZ-305` and `AZ-700` repositories
(snapshot of 2026-12-12). Those repositories and their github.io sites were left unchanged.

### CCAF: tasks + course in one library

- Scenarios and task statements have no text page of their own (owner's choice, 2026-12-24: no duplicates). Their old
  addresses lead to their code pages: each task's `…/task<X><letter>` is its own page (its domain's project showing only
  that task, written by `src/ccaf-live/build_live.py`), and `…/scenario<N>` leads to `live-example<N>`.
- On a domain's code page, each task's section has **From the course**: the course-guide lectures on the same topic, with
  their description, problem, solution, flow and sample code. The samples are the project's `course/` folder.
- `src/ccaf/content/course-map.json` decides, per lecture, which task it goes under and which
  parts are shown. A lecture the task already covers as well or better is left out.
  The build fails if a lecture is missing from the map.
- Lectures that fit no task statement are on `/CCAF/course/extras` ("More from the course").
- `/CCAF/course/topics` is the course's topic checklist (in the library's domain numbering),
  `/CCAF/course/lectures` finds where any course lecture now lives, and the CCAF home shows the
  exam's format and domain weights.
- These three course pages are published but not listed: since 2026-12-23 the left menu, the home page
  cards and the ←/→ pager leave the "Course Guide" group out (`listed()` in `src/ccaf/build_site.py`).
  Their addresses still work, and the home page's exam box still links to them.
- `src/ccaf/content/course-merge-review.md` lists the decisions and the issues the review found.

## Build and preview

Python 3.12+. CCAF reads its workbooks with `openpyxl`; the live examples validate with `jsonschema`.

```bash
pip install openpyxl==3.1.5 jsonschema==4.26.0
python build.py            # build everything into _site/ and check every link
python build.py --strict   # also fail on any builder warning (CI runs this)
python serve.py            # preview at http://localhost:8000/ (serves extensionless addresses like Pages does)
```

`build.py` runs each library's `build_site.py`, copies the results into `_site/`, then checks
that every internal link and `#anchor` resolves, no link still uses `pages/`, `.html` or an old flat address, and no
page has an AI key baked in. Each library's own notes are in its `CLAUDE.md`.

## Project workflow

`src/project-workflow/index.html` is a page to read before starting a project with Claude: ten steps drawn from the CCAF
tasks, each decision as a flowchart you can click through, and one finished prompt with the setup files it leads to and a
replay of the run. The reader writes their own prompt. It is one file with its own styles and script, in the CCAF
library's frame: its top bar, its fonts and colours, and its left menu, which `build.py` copies from the built library
home page into the `<!-- CCAF-NAV -->` marker (`kickoff_page()`); the guide's ten steps are the right pane. `build.py`
publishes it at https://edu.manzill.com/project-kickoff, where a kickoff form stood before. The CCAF library links to it
from its Guides group (left menu and home page); the homepage doesn't.

## CCAF Code Explorer

`src/ccaf-code/` turns the CCAF exam syllabus (5 domains, 55 topics) into an example repository and a page to browse it:

- `repo/` is the repository: one folder per domain, one file (or folder) per topic. Each file opens with the topic,
  what the exam tests and the key ideas, and the code is explained by multi-line comments. Every folder has a README.
- `toc.json` is the syllabus: domain, weight, topics, and the path each topic opens.
- `viewer.html` is the page: the repo tree on the left, the open file in the middle, the syllabus on the right.
  Picking a topic opens its file in the tree and the middle; opening a file marks its topic.
- `build_viewer.py` (run by `build.py`) embeds `toc.json` and the files into `site/index.html` and zips `repo/` into
  `site/ccaf-examples.zip`. It fails if a topic points at a missing path.

To add or move a topic, change `toc.json` and the file together, then run `python build.py --strict`.

## Live examples and exercises

`src/ccaf-live/` holds one complete project for each of the exam's 6 scenarios (`scenarios/1` … `6`) and 4 hands-on
exercises (`exercises/1` … `4`), with 56 programs in all. A scenario's menu entry opens its live example, and the
Exercises group lists the exercises.
In the same format it holds the library's own two workbook sections as code. The Scenario and Task entries of the CCAF
left menu and home page open these pages. The sheets' questions are in the practice assessments:

- `cases/N`: the case studies of scenario N's sheet, one complete project per case study (24 in all), all in one
  tree on one page (`live-case-studies<N>`). The right pane shows the scenario's text, then a section per case study:
  its problem, word for word from the workbook, the developer steps with links to the files that do them, and how its project works.
- `domains/N`: exam domain N as one project with one program per task statement (30 in all), on one page
  (`live-domain<N>`). The right pane has a section per task: the problem and the fix, the program's steps with links to their lines, and the course lectures.
- `workbook.py` reads the two CCAF workbooks, and the build checks every quoted title and problem line against them.
  `python workbook.py case 1 2` and `python workbook.py task 1.5` print a sheet for an author.

For all four kinds:

- Each folder has a `pages.json` (key files and exam tasks per program) and a `repo/`: real folders with a README each,
  an exam header on every key file, and tests. Readers see it, run it and download it. `briefs.json` has the exam's own texts, word for word.
- `live.html` is the page. Left: the project's folders. Middle: the project's README until a file is opened, then its code. Right: the exam's text, one
  numbered point per sentence and nothing else, whose words or steps open the code that does them; or the terminal. One is open, the other is a slim bar, and a click on a bar swaps them. **Run** opens the terminal and executes the open file's program in the visitor's browser (Pyodide, from jsDelivr) with scripted Claude replies, so it needs no key.
- On a laptop the same files run with `python -m folder.module`, and with real Claude with `--live`: copy `.env.example` to `.env` and put
  your key after `ANTHROPIC_API_KEY=`. `.env` is git-ignored; never add one here.
- `build_live.py` (run by `build.py`) runs every program and every project's tests, saves the output into the page as the fallback, and fails on
  a crash, a `FAIL` line, a `# Step n:` with no output or no explaining comment (`# ...`, printed by `explain.py`) in the run, a folder with no README, a missing exam header, or anything that looks like a key. `python build_live.py --only scenarios/1` (or `cases/1`, `domains/1`) checks one folder.
- `common/` holds the files every `repo/` shares; change them there, then run `python build_live.py --sync`.
- `AUTHORING.md` has the rules for writing a page.

## Publishing

`.github/workflows/pages.yml` builds and deploys `_site/` on every push to `main`.

- In this repository: **Settings → Pages → Build and deployment → Source = GitHub Actions**.
- Custom domain: `edu.manzill.com` (Settings → Pages → Custom domain), with a DNS **CNAME**
  record `edu` → `manzill-surolia.github.io`, and **Enforce HTTPS** ticked.
- `src/` is never published; only the built `_site/` is. The CCAF exam guide PDF is not in
  this repository.
