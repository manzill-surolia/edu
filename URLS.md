# URL pattern for edu.manzill.com

Every exam library follows this pattern. Use it for any new exam, so all addresses read the same way.
The rules are code in `src/sitekit.py`; change this file and that one together.

## The pattern

```
/<EXAM>/<page-name>/<domain>/<number>
```

| Part | Rule | Example |
| --- | --- | --- |
| `<EXAM>` | The exam code, in capitals, as on the homepage nav | `AZ-305`, `AZ-700`, `CCAF` |
| `<page-name>` | The page's own title, all lowercase: `&` becomes "and", and any run of other characters (spaces, commas, dots, slashes, colons) becomes one hyphen | "Backup and disaster recovery" → `backup-and-disaster-recovery` |
| `<domain>` | `d` + the exam domain number; `foundations` for prerequisite pages outside the domains | `d3`, `foundations` |
| `<number>` | Domain number + the item's position as a letter (1 → a, 2 → b, …); `f` + number for foundations | 3.1 → `3a`, 4.4 → `4d`, F.5 → `f5` |

Examples:

- `/AZ-305/backup-and-disaster-recovery/d3/3a`: AZ-305, Domain 3, item 3.1
- `/AZ-305/design-network-solutions/d4/4d`: AZ-305, Domain 4, item 4.4
- `/AZ-305/microsoft-cloud-adoption-framework/foundations/f5`: AZ-305 Foundations, F.5
- `/AZ-700/ip-addressing-for-azure-resources/d1/1a`: AZ-700, Skill 1.1
- `/CCAF/agentic-loop-implementation/d1/1a`: CCAF, Task 1.1
- `/CCAF/configure-claude-md-files-with-appropriate-hierarchy-scoping-and-modular-organization/d3/3a`: the full title is used even when it's long

Rules of thumb:

- All lowercase after the exam code. No `.html`, and no trailing slash.
- Use the full title as written on the page; don't shorten or reword it for the URL.
- The page name may not be one of the fixed section names below (`case-study`, `assessment`, …), `assets`, `data`, or an earlier address folder (`task`, `skill`, `domain`, `foundation`); the build stops if it is.

## Fixed pages (not domain topics)

These keep a short `<section>/<number>` form:

| Page | Address |
| --- | --- |
| Library home | `/<EXAM>/` |
| Case study N | `/<EXAM>/case-study/N` |
| Practice assessment N | `/<EXAM>/assessment/N` |
| Workflow N | `/<EXAM>/workflow/N` |
| Cheat sheet for domain N | `/<EXAM>/cheat-sheet/N` (foundations: `/<EXAM>/cheat-sheet/f`) |
| Mindmap | `/<EXAM>/mindmap` |
| CCAF course guide | `/CCAF/course/extras`, `/CCAF/course/topics`, `/CCAF/course/lectures` |

## Internal slugs (what a builder names its pages)

A builder names pages by these slugs. `sitekit` turns them into the addresses above, and content files refer to pages by them:

| Slug | Page | Published as |
| --- | --- | --- |
| `task-X-Y` | Domain X, item X.Y (task, skill or objective) | `<page-name>/dX/X<letter>` |
| `found-N` | Foundations page N | `<page-name>/foundations/fN` |
| `scenario-N` | Case study N | `case-study/N` |
| `assessment-N` | Practice assessment N | `assessment/N` |
| `workflow-N` | Workflow N | `workflow/N` |
| `cheatsheet-N` | Cheat sheet N (`cheatsheet-0` for foundations) | `cheat-sheet/N` (`cheat-sheet/f`) |
| `mindmap` | Mindmap | `mindmap` |

A builder writes ordinary links between its pages (`task-3-2.html#step-1`); `Site.rewrite()` turns them into relative links to the published addresses.

## Old addresses never break

When an address changes, keep the old one working:

- Each page lists its earlier addresses in `aliases` (see `sitekit.aliases`). The build writes a redirect page at each one, keeping the `#anchor`.
  Today that covers `task-3a`, `task/3a` / `skill/3a` / `domain/3a`, `found-5` and `foundation/5`.
- A folder on its own leads somewhere useful. `/AZ-305/backup-and-disaster-recovery/` and `.../d3/` open the page; `/AZ-305/case-study/` opens the library home.
- `/404.html` (written by `build.py`) catches everything else:
  - the old github.io form `/CCAF/pages/task-3-2.html`;
  - a trailing slash, or other letter case;
  - a page name that is out of date after a title change (`/<EXAM>/<old-name>/d3/3a` still finds `3a`).
- If you change the pattern, add the current form to `aliases` before you switch.

## Adding a new exam

1. Put its builder in `src/<exam>/` (a `build_site.py` writing into `src/<exam>/site/`, with hand-written `site/assets/`).
2. Name pages with the internal slugs above, and title each domain item with its exam objective.
3. In the builder, create `Site(SITE, {slug: title}, legacy_task_dir=...)` from `sitekit` (any unused folder name works for a new exam). Write every page through `site.write(site.file(slug), site.rewrite(html, slug))`, the index through `site.rewrite(html)`, and call `site.write_redirects()`. Put `"href": site.path(slug)` and `"aliases": site.aliases(slug)` in `data/index.json`.
4. Add the exam to `LIBRARIES` in `build.py` and to the homepage nav in `index.html`.
5. Run `python build.py --strict`, then `python serve.py` and open `http://localhost:8000/<EXAM>/`. The build checks every link and `#anchor`, and fails if a link still uses `.html`, `pages/`, or an old address.
