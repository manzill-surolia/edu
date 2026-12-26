# URL pattern for the exam libraries

Every exam library follows this pattern. Use it for any new exam, so all addresses read the same way.
Each library is its own repo, named after its exam code, and GitHub Pages serves it at
`manzill-surolia.github.io/<repo name>/`: that is the `/<EXAM>/` below. The rules are code in `src/sitekit.py`, the same
file in every exam repo; change this file and all the copies together.

## The pattern

```
/<EXAM>/<page-name>/<label><number>              most pages
/<EXAM>/<family>/<page-name>/<label><number>     domain items and foundations pages
```

Parent family / title / sequence number. Each part is used when it has a name:
- a page in a named family (a domain, or Foundations) sits in that family's folder;
- the page's title is its page name; the family's own cheat sheet sits straight in the family folder (`identity-governance-and-monitoring/cheat-sheet1`, `foundations/cheat-sheetf0`);
- the last part is always the label and number, with no further slashes. A page with no number (mindmap) keeps its plain address.

| Part | Rule | Example |
| --- | --- | --- |
| `<EXAM>` | The exam code, in capitals, as on the homepage nav; also the repo's name | `AZ-305`, `AZ-700`, `CCAF` |
| `<family>` | Domain items: the domain's name; foundations pages: `foundations`. The name is written the same way as a page name, without "Domain N" | "Domain 1 · Identity, governance & monitoring" → `identity-governance-and-monitoring` |
| `<page-name>` | The page's own title, all lowercase: `&` becomes "and", and any run of other characters (spaces, commas, dots, slashes, colons) becomes one hyphen | "Azure Front Door" → `azure-front-door` |
| `<label>` | What the exam calls this kind of page, lowercase | `skill`, `task`, `domain`, `case-study`, `scenario`, `workflow`, `live-example`, `live-domain`, `exercise` |
| `<number>` | Its number. Domain items: the domain number + the item's position as a letter (1 → a, 2 → b, …) | Skill 3.3 → `3c`, Case study 5 → `5` |

Examples:

- `/AZ-700/application-delivery-services/azure-front-door/skill3c`: AZ-700, Skill 3.3
- `/AZ-700/adventure-works-global-branches-with-virtual-wan/case-study5`: AZ-700, Case study 5
- `/AZ-305/business-continuity/backup-and-disaster-recovery/domain3a`: AZ-305, Domain 3, item 3.1
- `/AZ-305/identity-governance-and-monitoring/logging-and-monitoring/domain1a`: AZ-305, Domain 1, item 1.1
- `/AZ-305/foundations/microsoft-cloud-adoption-framework/foundation5`: AZ-305 Foundations, F.5
- `/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a`: CCAF, Task 1.1
- `/CCAF/customer-support-resolution-agent/live-example1`: CCAF, Scenario 1 (its runnable code)
- `/CCAF/agentic-architecture-and-orchestration/live-domain1`: CCAF, Domain 1 as one project, a program per task
- `/CCAF/build-a-multi-tool-agent-with-escalation-logic/exercise1`: CCAF, Exercise 1
- `/CCAF/claude-code-configuration-and-workflows/configure-claude-md-files-with-appropriate-hierarchy-scoping-and-modular-organization/task3a`: the full title is used even when it's long

Rules of thumb:

- All lowercase after the exam code. No `.html`, and no trailing slash.
- Use the full title as written on the page; don't shorten or reword it for the URL.
- A page name may not be `assets`, `data`, `mindmap`, `final-cheat-sheet`, or a folder the AZ libraries' redirect pages use (`task`, `skill`, `domain`, `foundation`, `case-study`, `assessment`, `workflow`, `cheat-sheet`, `practice-exam`). The build stops if it is.

## Every page type

| Page | Address | Example |
| --- | --- | --- |
| Domain item (task, skill, objective) | `<domain>/<page-name>/<item word><X><letter>` | `/AZ-700/application-delivery-services/azure-front-door/skill3c` |
| Foundations page N | `foundations/<page-name>/foundation<N>` | `/AZ-305/foundations/microsoft-cloud-adoption-framework/foundation5` |
| Case study N | `<page-name>/<case word><N>` | `/AZ-700/contoso-hub-spoke-landing-zone/case-study1` |
| Workflow N | `<page-name>/workflow<N>` | `/AZ-700/build-a-hub-spoke-network/workflow1` |
| Cheat sheet for domain N | `<domain name>/cheat-sheet<N>`, where the name is the title without "Domain N: " | `/AZ-700/core-networking-infrastructure/cheat-sheet1` |
| Cheat sheet for foundations | `foundations/cheat-sheetf0` | `/AZ-305/foundations/cheat-sheetf0` |
| Practice assessment N | `<page-name>/assessment<N>`; the name is the assessment's title (the topics or case studies it covers), without "Practice exam · case studies" (AZ-305 → `s1-and-s2/assessment1`; CCAF's six Architect ones all cover everything → `full-syllabus/assessment1`; its three for the Associate exam → `associate/assessment1`) | `/AZ-700/hub-spoke-hybrid-private-paas-virtual-wan-troubleshooting/assessment4` |
| CCAF scenario N: its live example | `<scenario's page-name>/live-example<N>` | `/CCAF/structured-data-extraction/live-example6` |
| CCAF task X.Y: its code page | `<domain>/<page-name>/task<X><letter>`, written by `src/ccaf-live/build_live.py` (the domain's project showing only that task) | `/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a` |
| Domain N in code (CCAF) | `<domain name>/live-domain<N>`, in the domain's folder | `/CCAF/agentic-architecture-and-orchestration/live-domain1` |
| Hands-on exercise N (CCAF) | `<page-name>/exercise<N>` | `/CCAF/build-a-structured-data-extraction-pipeline/exercise3` |
| Mindmap (AZ libraries) | `mindmap` | `/AZ-700/mindmap` |
| CCAF Final Cheat Sheet (the exact names, exam traps, last-hour lines and anti-patterns on one page; last in the menu) | `final-cheat-sheet` | `/CCAF/final-cheat-sheet` |
| Library home | `/<EXAM>/` | `/AZ-700/` |

Live examples, domains in code and exercises come from `src/ccaf-live/build_live.py`, which builds their addresses with
`sitekit.name_slug`. Each is one page: the open file is in the address after `#/` (`/CCAF/customer-support-resolution-agent/live-example1#/agent/loop.py`), and its code to
download is the same address plus `.zip`.

### The words per exam

Each builder passes these to `Site(..., item=..., case=...)`:

| Exam | Item word (the page says) | Case word (the page says) |
| --- | --- | --- |
| AZ-305 | `domain` ("1.1" under "Domain 1 · …") | `case-study` ("S1") |
| AZ-700 | `skill` ("Skill 3.3") | `case-study` ("Case study 5") |
| CCAF | `task` ("Task 1.1") | `scenario` ("Scenario 1") |
| New exam | the word its pages use: "Objective 2.1" → `objective`, "Skill" → `skill`; plain numbers under domains → `domain` | the word its pages use, else `case-study` |

## Internal slugs (what a builder names its pages)

A builder names pages by these slugs. `sitekit` turns them into the addresses above, and content files refer to pages by them:

| Slug | Page |
| --- | --- |
| `task-X-Y` | Domain X, item X.Y |
| `found-N` | Foundations page N |
| `scenario-N` | Case study N |
| `assessment-N` | Practice assessment N |
| `workflow-N` | Workflow N |
| `cheatsheet-N` | Cheat sheet N (`cheatsheet-0` for foundations) |
| `mindmap` | Mindmap |

A builder writes ordinary links between its pages (`task-3-2.html#step-1`); `Site.rewrite()` turns them into relative links to the published addresses.

## A page replaced by a code page

`Site(..., moved={slug: address})` publishes no page for a slug: links to it lead to `address`, a page another builder
writes. CCAF uses it for its scenarios (`scenario-3` → `live-example3`) and task statements (each task's own address,
written by `build_live.py`), because the concepts and assessments link to them by slug.

## Earlier addresses

A CCAF page has only its current address: when one changes, update every link to it. The build fails on a link to a
missing page, and on any link in an old form (`.html`, `pages/`, a flat `task-3b` or `scenario-1`).

The AZ libraries keep theirs. `Site(..., legacy_task_dir=...)` turns this on: each page's earlier addresses are worked
out by `sitekit.aliases` (flat `task-3c`; section folders `skill/3c`, `case-study/1`; `<page-name>/d3/3c`;
`practice-exam/assessment4`; pages without their family folder), and `write_redirects()` writes a redirect page at
each, keeping the `#anchor`. `/<EXAM>/404.html` (written by `build.py`) also sends their old forms and out-of-date page names
(`/AZ-700/<old-name>/skill3c`) to the page.

In every library a folder on its own leads somewhere useful (`write_redirects()`): a folder holding one page opens it, a
folder shared by several pages opens the library home. `/<EXAM>/404.html` also fixes a trailing slash, `.html` or other letter
case.

## Adding a new exam

1. Create a public repo named with the exam code in capitals (`AZ-104`). Copy `build.py`, `serve.py`, `.gitignore`,
   `src/sitekit.py` and `.github/workflows/pages.yml` from the `AZ-305` repo, and set the exam code at the top of
   `build.py` and in the workflow's `path`.
2. Put its builder in `src/<exam>/` (a `build_site.py` writing into `src/<exam>/site/`, with hand-written `site/assets/`).
3. Name pages with the internal slugs above, and title each page as it should read in the URL.
4. In the builder, create `Site(SITE, {slug: title}, item=..., case=...)` from `sitekit`.
   - `item` and `case` come from the table above.
   - Domain names come from the cheat sheet titles ("Domain 3: Application delivery services"); with no cheat sheets, pass `domains={3: "Application delivery services", ...}`.
   - Write every page through `site.write(site.file(slug), site.rewrite(html, slug))`, the index through `site.rewrite(html)`, and call `site.write_redirects()`.
   - Put `"href": site.path(slug)` in `data/index.json`.
5. Run `python build.py --strict`, then `python serve.py` and open `http://localhost:8000/<EXAM>/`. The build checks every link and `#anchor`, and fails if a link still uses `.html`, `pages/`, or an old address.
6. In the new repo, set **Settings → Pages → Source** to **GitHub Actions**, then push to `main`.
7. In `index.html` of the `Climb-to-be-certified` repo, turn on the exam's "Coming soon" step, or add a step (its
   `CLAUDE.md` says how).
