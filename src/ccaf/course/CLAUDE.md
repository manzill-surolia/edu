# CLAUDE.md

## What this is

The course guide's source: `CCA-F_Course_Content_Guide.docx`, the lecture index for the Claude Certified Architect —
Foundations course, and `samples/`, the sample code for each lecture (format: `samples/README.md`). The Word document
is the only source of truth for course content. Nothing here is published on its own: `../course_merge.py` loads
`build_site.py`'s `collect()`, and the CCAF build shows the lectures that `../content/course-map.json` sends to a task
(their samples go in each domain project's `course/` folder; the course overview gives the home page its domain weights).

There are no dependencies: the parser uses only the Python standard library. `CCAF-Course-Structure.md` is a reference
copy of the public Udemy outline; nothing reads it. Run `python build.py --strict` at the repo root and expect
`course: 136 lectures` unless the document changes.

The parse fails in three cases: the number of lectures parsed differs from the number of `L_*` bookmarks; a Heading 1
has a bookmark other than `OVERVIEW`, `SYLLABUS`, `INDEX` or `P*`; or an `L_` Heading 3 doesn't start with a lecture ref.

## Parsing

**`guide_parse.py` parses the .docx with `zipfile` and `xml.etree`.** The structure comes from the document's
bookmarks, not from guessing at the text:

| Bookmark | What it is |
|---|---|
| `OVERVIEW` | Course & Exam Overview |
| `P0`–`P6` | parts (Introduction, Domain 1–5, Practice Exams) |
| `M_<code>` | modules (Heading 2) |
| `L_<code>_<nn>` | lectures (Heading 3) |
| `SYLLABUS`, `S_D1`–`S_D5` | exam syllabus and its domains |
| `INDEX` | A–Z lecture index |

**Domain numbering differs between the parts and the syllabus.** Parts, module codes and `samples/` folders use the
course's numbering. The syllabus (`S_D1`–`S_D5`) uses the exam blueprint's, which swaps domains 2–4:

- course Domain 2 (Tool Design & MCP) is exam D4;
- course Domain 3 (Claude Code) is exam D2;
- course Domain 4 (Prompt Engineering) is exam D3.

Both sides match their sources, so don't "fix" either one.

The parser classifies paragraphs with these rules, in this order. The first match wins:

1. **Lecture headings:** Heading 3 paragraphs with an `L_` bookmark, in the form `<ref>   <title><TAB><duration>`.
   A Heading 3 with no `L_` bookmark goes on to the rules below.
2. **Stats lines:** the first plain paragraph after a part or module heading becomes that part's or module's `meta`.
3. **Quiz and practice-exam lines:** paragraphs shaded `FBEFEA` that start with `QUIZ:` or `PRACTICE EXAM:`.
4. **"No description provided…":** becomes muted prose, not a note, even though it's italic in Word.
5. **List items:** paragraphs with `numPr` set.
6. **Sub-headings:** all-bold paragraphs.
7. **Notes:** all-italic paragraphs.
8. **Prose:** everything else.

So a bold list item stays a list item, and a bold-italic line becomes a sub-heading.

Other parsing rules:

- **Word-only text:** `WORD_ONLY` drops sentences that only make sense inside Word (Table of Contents, bookmarks, page
  numbers). `WORD_ONLY_COLUMNS` drops the index table's "Page" column.
- **Ids:** lecture ids come from the bookmarks (`L_1A_01` → `l-1a-01`); an old link to a lecture on a task page
  (`#l-1a-01`) still opens its sample.
- **Slugs:** page slugs come from the serial (`1a`, `px`). `M_0` gets the serial `Intro` (`MODULE_SERIAL`), so its
  sample folder is `samples/Intro/`.

## Samples

- `attach_samples()` adds each lecture's explainer and sample files after its description, or a placeholder if there
  are none. Files match when their name starts with a lecture ref (`SAMPLE_NAME`), wherever they sit under `samples/`.
- `explainer()` reads the Problem / Solution / Flow header from the first file of a lecture's samples
  (format: `samples/README.md`) into an `explainer` block.
- Block kinds are `heading`, `lecture`, `prose`, `note`, `list`, `table`, `assessment`, `explainer`, `code` and
  `placeholder`. Every block has `lines`, or `rows` for tables.
