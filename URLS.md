# URL pattern for edu.manzill.com

Every exam library follows this pattern. Use it for any new exam, so all addresses read the same way.
The rules are code in `src/sitekit.py`; change this file and that one together.

## The pattern

```
/<EXAM>/<page-name>/<label><number>              most pages
/<EXAM>/<family>/<page-name>/<label><number>     domain items and foundations pages
```

Parent family / title / sequence number. Each part is used when it has a name:
- a page in a named family (a domain, or Foundations) sits in that family's folder;
- the page's title is its page name; the family's own cheat sheet sits straight in the family folder (`identity-governance-and-monitoring/cheat-sheet1`, `foundations/cheat-sheetf0`);
- the last part is always the label and number, with no further slashes. A page with no number (mindmap, course pages) keeps its plain address.

| Part | Rule | Example |
| --- | --- | --- |
| `<EXAM>` | The exam code, in capitals, as on the homepage nav | `AZ-305`, `AZ-700`, `CCAF` |
| `<family>` | Domain items: the domain's name; foundations pages: `foundations`. The name is written the same way as a page name, without "Domain N" | "Domain 1 · Identity, governance & monitoring" → `identity-governance-and-monitoring` |
| `<page-name>` | The page's own title, all lowercase: `&` becomes "and", and any run of other characters (spaces, commas, dots, slashes, colons) becomes one hyphen | "Azure Front Door" → `azure-front-door` |
| `<label>` | What the exam calls this kind of page, lowercase | `skill`, `task`, `domain`, `case-study`, `scenario`, `workflow`, `live-example`, `live-case-studies`, `live-domain`, `exercise` |
| `<number>` | Its number. Domain items: the domain number + the item's position as a letter (1 → a, 2 → b, …) | Skill 3.3 → `3c`, Case study 5 → `5` |

Examples:

- `/AZ-700/application-delivery-services/azure-front-door/skill3c`: AZ-700, Skill 3.3
- `/AZ-700/adventure-works-global-branches-with-virtual-wan/case-study5`: AZ-700, Case study 5
- `/AZ-305/business-continuity/backup-and-disaster-recovery/domain3a`: AZ-305, Domain 3, item 3.1
- `/AZ-305/identity-governance-and-monitoring/logging-and-monitoring/domain1a`: AZ-305, Domain 1, item 1.1
- `/AZ-305/foundations/microsoft-cloud-adoption-framework/foundation5`: AZ-305 Foundations, F.5
- `/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a`: CCAF, Task 1.1
- `/CCAF/customer-support-resolution-agent/scenario1`: CCAF, Scenario 1
- `/CCAF/customer-support-resolution-agent/live-example1`: CCAF, the runnable code for Scenario 1
- `/CCAF/customer-support-resolution-agent/live-case-studies1`: CCAF, Scenario 1's case studies as projects you can run
- `/CCAF/agentic-architecture-and-orchestration/live-domain1`: CCAF, Domain 1 as one project, a program per task
- `/CCAF/build-a-multi-tool-agent-with-escalation-logic/exercise1`: CCAF, Exercise 1
- `/CCAF/claude-code-configuration-and-workflows/configure-claude-md-files-with-appropriate-hierarchy-scoping-and-modular-organization/task3a`: the full title is used even when it's long

Rules of thumb:

- All lowercase after the exam code. No `.html`, and no trailing slash.
- Use the full title as written on the page; don't shorten or reword it for the URL.
- A page name may not be `assets`, `data`, `course`, `mindmap`, `final-cheat-sheet`, or a folder of an earlier address (`task`, `skill`, `domain`, `foundation`, `case-study`, `assessment`, `workflow`, `cheat-sheet`, `practice-exam`). The build stops if it is.

## Every page type

| Page | Address | Example |
| --- | --- | --- |
| Domain item (task, skill, objective) | `<domain>/<page-name>/<item word><X><letter>` | `/AZ-700/application-delivery-services/azure-front-door/skill3c` |
| Foundations page N | `foundations/<page-name>/foundation<N>` | `/AZ-305/foundations/microsoft-cloud-adoption-framework/foundation5` |
| Case study N | `<page-name>/<case word><N>` | `/AZ-700/contoso-hub-spoke-landing-zone/case-study1` |
| Workflow N | `<page-name>/workflow<N>` | `/AZ-700/build-a-hub-spoke-network/workflow1` |
| Cheat sheet for domain N | `<domain name>/cheat-sheet<N>`, where the name is the title without "Domain N: " | `/AZ-700/core-networking-infrastructure/cheat-sheet1` |
| Cheat sheet for foundations | `foundations/cheat-sheetf0` | `/AZ-305/foundations/cheat-sheetf0` |
| Practice assessment N | `<page-name>/assessment<N>`; the name is the assessment's title (the topics or case studies it covers), without "Practice exam · case studies" (AZ-305 → `s1-and-s2/assessment1`; CCAF's five all cover everything → `full-syllabus/assessment1`) | `/AZ-700/hub-spoke-hybrid-private-paas-virtual-wan-troubleshooting/assessment4` |
| Live example for scenario N (CCAF) | `<scenario's page-name>/live-example<N>`, beside `scenario<N>` | `/CCAF/structured-data-extraction/live-example6` |
| Case studies of scenario N in code (CCAF) | `<scenario's page-name>/live-case-studies<N>`, beside `scenario<N>` | `/CCAF/customer-support-resolution-agent/live-case-studies1` |
| CCAF scenario N (no study page since 24 Dec 2026) | `<page-name>/scenario<N>` redirects to `live-example<N>` | `/CCAF/multi-agent-research-system/scenario3` |
| CCAF task X.Y (since 24 Dec 2026: the task's code page) | `<domain>/<page-name>/task<X><letter>`, written by `src/ccaf-live/build_live.py` (the domain's project showing only that task); its old forms redirect there | `/CCAF/agentic-architecture-and-orchestration/agentic-loop-implementation/task1a` |
| Domain N in code (CCAF) | `<domain name>/live-domain<N>`, in the domain's folder beside `cheat-sheet<N>` | `/CCAF/agentic-architecture-and-orchestration/live-domain1` |
| Hands-on exercise N (CCAF) | `<page-name>/exercise<N>` | `/CCAF/build-a-structured-data-extraction-pipeline/exercise3` |
| Mindmap | `mindmap` | `/AZ-700/mindmap` |
| CCAF Final Cheat Sheet (the exact names, exam traps, last-hour lines and anti-patterns on one page; last in the menu) | `final-cheat-sheet` | `/CCAF/final-cheat-sheet` |
| CCAF course guide (published, but not in the menu) | `course/extras`, `course/topics`, `course/lectures` | `/CCAF/course/topics` |
| Library home | `/<EXAM>/` | `/AZ-700/` |

Two pages sit outside the exam libraries, so `sitekit` doesn't name them. `build.py` puts both there, and the CCAF library links to each from its Guides group (left menu and home page cards):
- `/project-kickoff`, how to run a project with Claude, step by step (`src/project-workflow/index.html`);
- `/ccaf-code`, the CCAF Code Explorer: the exam syllabus as an example repo (`src/ccaf-code/`). It is one page: the open file is in the address after `#/` (`/ccaf-code/#/03-prompt-engineering-and-structured-output/09_structured_outputs.py`), and `/ccaf-code/ccaf-examples.zip` is the repo to download.

Live examples, case studies in code, domains in code and exercises come from `src/ccaf-live/build_live.py`, which builds their addresses with
`sitekit.name_slug`. Each is one page: the open file is in the address after `#/` (`/CCAF/customer-support-resolution-agent/live-example1#/agent/loop.py`;
on a case-studies page the path starts with the case study's project, `live-case-studies1#/1-tool-ordering/agent/loop.py`), and its code to
download is the same address plus `.zip`. When a file in a `repo/` moves, add its old path to `moved` in that folder's `pages.json`, so old links still open it.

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

`Site(..., moved={slug: address})` retires a page without breaking anything: it isn't published, links to it lead to `address`, and all
its addresses, the last one included, become redirect pages. `moved_anchors` does the same for a link to one `#anchor`: in this site's pages, a link to
a course lecture (`task-5-1.html#l-5a-04`) becomes one to its sample file (`live-domain5#/course/5A/5A.04.py`). CCAF uses it for its scenarios and task statements.

## Old addresses never break

When an address changes, keep the old one working:

- Each page lists every earlier address in `aliases` (`sitekit.aliases`). The build writes a redirect page at each one, keeping the `#anchor`.
  On 12 Dec 2026 that covers four earlier layouts:
  - flat: `task-3c`, `scenario-1`, `found-5`;
  - section folders: `skill/3c`, `foundation/5`, `case-study/1`, `assessment/1`, `workflow/1`, `cheat-sheet/1`;
  - `<page-name>/d3/3c`, `<page-name>/foundations/f5` and `practice-exam/assessment4`;
  - pages without their family folder: `<page-name>/skill3c`, `<page-name>/foundation5`; and `foundations/cheat-sheetf`.
- When a page gets a new title, its old address can't be worked out from the title any more. List it in the builder's
  `Site(..., earlier={slug: [addresses]})`. The CCAF assessments do this: until 23 Dec 2026 each was named after the four
  scenarios it covered (`customer-support-code-generation-multi-agent-research-data-extraction/assessment1`).
- A folder on its own leads somewhere useful. `/AZ-700/azure-front-door/` opens its page; a folder shared by two pages, or an old folder like `/AZ-700/case-study/`, opens the library home.
- `/404.html` (written by `build.py`) catches everything else:
  - the old github.io form `/CCAF/pages/task-3-2.html`;
  - a trailing slash, or other letter case (`/AZ-700/Adventure-Works-…/case-study5`);
  - a page name that is out of date after a title change (`/AZ-700/<old-name>/skill3c` still finds `skill3c`).
- If you change the pattern again, add the current form to `aliases` before you switch.

## Adding a new exam

1. Put its builder in `src/<exam>/` (a `build_site.py` writing into `src/<exam>/site/`, with hand-written `site/assets/`).
2. Name pages with the internal slugs above, and title each page as it should read in the URL.
3. In the builder, create `Site(SITE, {slug: title}, item=..., case=..., legacy_task_dir=...)` from `sitekit`.
   - `item` and `case` come from the table above.
   - Domain names come from the cheat sheet titles ("Domain 3: Application delivery services"); with no cheat sheets, pass `domains={3: "Application delivery services", ...}`.
   - For a new exam, `legacy_task_dir` can be any unused folder name.
   - Write every page through `site.write(site.file(slug), site.rewrite(html, slug))`, the index through `site.rewrite(html)`, and call `site.write_redirects()`.
   - Put `"href": site.path(slug)` and `"aliases": site.aliases(slug)` in `data/index.json`.
4. Add the exam to `LIBRARIES` in `build.py` and to the homepage nav in `index.html`.
5. Run `python build.py --strict`, then `python serve.py` and open `http://localhost:8000/<EXAM>/`. The build checks every link and `#anchor`, and fails if a link still uses `.html`, `pages/`, or an old address.
