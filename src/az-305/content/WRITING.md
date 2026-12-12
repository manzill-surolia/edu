# Writing a content page

Every content page is one JSON file at `content/pages/<id>.json`:

- `F.1`–`F.6`: the Foundations pages, one per module of the AZ-305 prerequisites path (`content/skills.json` → `foundations`).
- `1.1`–`4.4`: one page per skill group of the exam (`content/skills.json` → `tasks`).
- `S1`–`S6`: case studies, about companies invented for this site.

`content/pages/1.1.json` is the reference page. Match its depth, tone and shape.

## Shape

```json
{
  "id": "2.1",
  "title": "Relational data",
  "summary": "One or two sentences under the title.",
  "objectives": ["Foundations and case studies only: 3-6 learning goals. Task pages get theirs from skills.json."],
  "explainer": {
    "title": "…", "problem": "A concrete situation and what goes wrong (2-4 sentences).",
    "solution": "How it's solved (2-4 sentences).",
    "lanes": [{"label": "Stage", "steps": ["Short step", "…"], "loop": false}]
  },
  "blocks": [ … ],
  "sources": [{"title": "Page title", "url": "https://learn.microsoft.com/en-us/…"}]
}
```

**Explainer limits:**
- 1–4 lanes.
- Each lane has 1–6 steps of 42 characters or fewer.
- Lane labels are 24 characters or fewer, with no colon.
- When there are several lanes, every lane needs a label.
- Steps are numbered 1..N across the lanes in reading order. Never write the numbers into the text.

## Blocks

| Block | JSON |
|---|---|
| Heading | `{"h": "Text"}`. On a task page, tag the section that teaches exam skill k: `{"h": "…", "skill": 2}`. Every skill of the task needs a tagged heading. |
| Paragraph | `{"p": "Text"}` or `{"p": ["para 1", "para 2"]}` |
| Bullet list | `{"ul": ["…", "…"]}`; numbered list: `{"ol": [...]}` |
| Table | `{"table": [["Header", "…"], ["cell", "…"]]}`. The first row is the header. |
| Callouts | `{"exam": "Exam tip"}`, `{"tip": "Good to know"}`, `{"warn": "Watch out"}` |
| Code | `{"code": [lines], "lang": "bicep"\|"bash"\|"powershell"\|"kql"\|"json"\|"yaml"\|"text", "file": "name.ext", "summary": "…", "notes": [{"from": 1, "to": 3, "text": "…"}]}` |
| MCQ | `{"mcq": {"title", "setup": [lines], "stem": "…?", "options": [{"text", "why"}], "answers": ["B"], "why": ["Key point: …"], "task": "2.1"}}` |

**Inline markup** in any text: `` `code` ``, `**bold**`, `[text](https://…)`.

**Code notes:**
- Every line that isn't blank, punctuation-only or a comment must fall inside some note's `from`–`to` range. The build counts uncovered lines.
- A note that starts `Step n: ` marks where step n of the explainer happens. The flow then links to it. Mark each step once per page, and mark at least half of the steps.
- Don't start any other note with "Step".
- `bash` means Azure CLI, and comments use `#`. Bicep and KQL use `//`.
- Code must be correct: real resource types, API versions that exist and real CLI flags.

**MCQs:**
- Options get the letters A, B, C… in order.
- `why` on an option is its reason. Start the reason of a correct option with `Correct.`
- A multiple-response item has 5 options and 2 answers, and its stem ends `? (Pick two.)`.
- Case-study questions need `"task"`: the exam skill group they test (`"2.1"`).
- Follow `content/mcq-style.md` exactly.

## Each page has

- **Explainer:** one, with 6–10 steps.
- **Headings:** 4–7 sections. On task pages, every skill is tagged.
- **Tables:** 2–5 comparison tables. This is where "which service or tier when" lives.
- **Code:** 2–3 annotated code samples, the things an architect actually writes or reads: Bicep, Azure CLI, Azure Policy JSON, KQL.
- **Callouts:** 3–5 `exam` callouts that teach how requirement wording maps to an answer. Add `warn` callouts for classic traps.
- **MCQs:**
  - 6 per page, under a final `{"h": "Practice questions"}` heading.
  - Task pages: 5 single-answer + 1 multiple-response.
  - Foundations: 6 single-answer.
  - Case studies: 6, one of them multiple-response, each with a `task`.
- **Sources:** 4–7 learn.microsoft.com links. Open each one to check it exists.

## Rules

- **Write in your own words.** Never copy sentences from Microsoft Learn. Facts and names are fine; prose is ours.
- **Use current names:** Microsoft Entra ID, Defender for Cloud, the Azure Monitor Agent (MMA was retired), Azure Container Apps, Front Door Standard/Premium and so on. If unsure about a limit, SKU or feature, check learn.microsoft.com before writing it.
- **Use invented company names.** No Contoso, Fabrikam, Northwind, Tailwind, Adventure Works or Woodgrove. Use `example.com` for addresses.
- **Write to an exam-prep standard.** Explain *why* and *when*, the trade-offs, and how requirement wording ("minimize cost", "least administrative effort", "RPO 5 minutes") points to the answer.

## Check your pages

```
python3 build_site.py --only=2.1,2.2
```

This writes nothing. It must print 0 `warning:` lines for your pages. The `mcq balance` line should show:
- the letters spread over A–D
- the correct option longest in 40% of questions or fewer
- a median ratio of 1.15 or less
- 0 giveaway words
- `all-correct-longest 0` for multiple response
