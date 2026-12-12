# URL pattern for edu.manzill.com

Every exam library follows this pattern. Use it for any new exam, so all addresses read the same way.
The rules are code in `src/sitekit.py`; change this file and that one together.

## The pattern

```
/<EXAM>/<page-name>/<label><number>
```

The page name, then one last part with no further slashes.

| Part | Rule | Example |
| --- | --- | --- |
| `<EXAM>` | The exam code, in capitals, as on the homepage nav | `AZ-305`, `AZ-700`, `CCAF` |
| `<page-name>` | The page's own title, all lowercase: `&` becomes "and", and any run of other characters (spaces, commas, dots, slashes, colons) becomes one hyphen | "Azure Front Door" → `azure-front-door` |
| `<label>` | What the exam calls this kind of page, lowercase | `skill`, `task`, `domain`, `case-study`, `scenario`, `workflow` |
| `<number>` | Its number. Domain items: the domain number + the item's position as a letter (1 → a, 2 → b, …) | Skill 3.3 → `3c`, Case study 5 → `5` |

Examples:

- `/AZ-700/azure-front-door/skill3c`: AZ-700, Skill 3.3
- `/AZ-700/adventure-works-global-branches-with-virtual-wan/case-study5`: AZ-700, Case study 5
- `/AZ-305/backup-and-disaster-recovery/domain3a`: AZ-305, Domain 3, item 3.1
- `/AZ-305/microsoft-cloud-adoption-framework/foundation5`: AZ-305 Foundations, F.5
- `/CCAF/agentic-loop-implementation/task1a`: CCAF, Task 1.1
- `/CCAF/customer-support-resolution-agent/scenario1`: CCAF, Scenario 1
- `/CCAF/configure-claude-md-files-with-appropriate-hierarchy-scoping-and-modular-organization/task3a`: the full title is used even when it's long

Rules of thumb:

- All lowercase after the exam code. No `.html`, and no trailing slash.
- Use the full title as written on the page; don't shorten or reword it for the URL.
- A page name may not be `assets`, `data`, `course`, `mindmap`, or a folder of an earlier address (`task`, `skill`, `domain`, `foundation`, `case-study`, `assessment`, `workflow`, `cheat-sheet`). The build stops if it is.

## Every page type

| Page | Address | Example |
| --- | --- | --- |
| Domain item (task, skill, objective) | `<page-name>/<item word><X><letter>` | `/AZ-700/azure-front-door/skill3c` |
| Foundations page N | `<page-name>/foundation<N>` | `/AZ-305/microsoft-cloud-adoption-framework/foundation5` |
| Case study N | `<page-name>/<case word><N>` | `/AZ-700/contoso-hub-spoke-landing-zone/case-study1` |
| Workflow N | `<page-name>/workflow<N>` | `/AZ-700/build-a-hub-spoke-network/workflow1` |
| Cheat sheet for domain N | `<domain name>/cheat-sheet<N>`, where the name is the title without "Domain N: " | `/AZ-700/core-networking-infrastructure/cheat-sheet1` |
| Cheat sheet for foundations | `foundations/cheat-sheetf` | `/AZ-305/foundations/cheat-sheetf` |
| Practice assessment N | `practice-exam/assessment<N>`; assessment titles list topics, so all share one name | `/AZ-700/practice-exam/assessment1` |
| Mindmap | `mindmap` | `/AZ-700/mindmap` |
| CCAF course guide | `course/extras`, `course/topics`, `course/lectures` | `/CCAF/course/topics` |
| Library home | `/<EXAM>/` | `/AZ-700/` |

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

## Old addresses never break

When an address changes, keep the old one working:

- Each page lists every earlier address in `aliases` (`sitekit.aliases`). The build writes a redirect page at each one, keeping the `#anchor`.
  On 12 Dec 2026 that covers three earlier layouts:
  - flat: `task-3c`, `scenario-1`, `found-5`;
  - section folders: `skill/3c`, `foundation/5`, `case-study/1`, `assessment/1`, `workflow/1`, `cheat-sheet/1`;
  - `<page-name>/d3/3c` and `<page-name>/foundations/f5`.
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
   - For a new exam, `legacy_task_dir` can be any unused folder name.
   - Write every page through `site.write(site.file(slug), site.rewrite(html, slug))`, the index through `site.rewrite(html)`, and call `site.write_redirects()`.
   - Put `"href": site.path(slug)` and `"aliases": site.aliases(slug)` in `data/index.json`.
4. Add the exam to `LIBRARIES` in `build.py` and to the homepage nav in `index.html`.
5. Run `python build.py --strict`, then `python serve.py` and open `http://localhost:8000/<EXAM>/`. The build checks every link and `#anchor`, and fails if a link still uses `.html`, `pages/`, or an old address.
