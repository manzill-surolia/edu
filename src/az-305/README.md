# AZ-305 Study Library

Unofficial study site for **AZ-305: Designing Microsoft Azure Infrastructure Solutions**.
Content is written in our own words. Each page links to its Microsoft Learn sources.

Live site: https://edu.manzill.com/AZ-305/ (built from the edu repo; see its README)

## What's inside

- **Foundations (F.1–F.6):** the AZ-305 prerequisites path: core components, compute and networking, storage, identity and security, the Cloud Adoption Framework and the Well-Architected Framework.
- **12 skill-group pages (1.1–4.4):** every skill in the exam outline (49 skills), each with an explainer, comparison tables, annotated Bicep / CLI / KQL samples and practice questions.
- **6 case studies:** invented companies with requirements and constraints, in the style of the exam's case studies.
- **34 decision trees and 6 workflows:** "which service when" choices, such as Front Door vs Application Gateway, SQL Database vs Managed Instance, Service Bus vs Event Grid.
- **Cheat sheets** per domain, plus a **mindmap** of the whole exam.
- **5 timed practice assessments:** 50 questions in 100 minutes each, at the exam's domain weights, with two case-study sections per form.
- An optional **"Ask about this page"** panel that uses your own AI API key, which stays in your browser.

## Build

Python 3.12+, standard library only.

```bash
python build_site.py            # build site/ and print the report
python build_site.py --strict   # fail on any warning (CI)
```

Preview with `python serve.py` from the edu repo root (links have no `.html`, so opening files from disk doesn't follow them). Every push to `main` of edu rebuilds and deploys the whole site.
See `CLAUDE.md` and `content/WRITING.md` for the content format.
