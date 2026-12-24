"""
100 short papers for the batch and the review, made from templates, each with its correct record ("gold").

They come in four kinds, 25 of each: abstract, narrative, table and bibliography. Two have a long raw-data appendix
with the funder on the last line. The scripted batch treats them as too long for the context window, so they are
split; real Claude reads them whole. Names, numbers and DOIs are all invented.
"""

from __future__ import annotations

KINDS = ("abstract", "narrative", "table", "bibliography")
OVERSIZED = (7, 58)
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
TOPICS = ("Standing desks", "Morning light", "Short naps", "Green tea", "Office plants", "Walking meetings",
          "Quiet rooms", "Screen breaks", "Cool offices", "Late lunches")
# 10 topics x 11 outcomes: every paper gets a title of its own, and none has the title of a few-shot example.
OUTCOMES = ("alertness", "mood", "sleep quality", "typing speed", "focus", "stress", "memory", "recall",
            "reaction time", "appetite", "eye strain")
FUNDERS = ("Northfield Trust", "Harbour Foundation", "Elm Street Fund", "City of Westmere", None)
AUTHORS = ("Okafor", "Lind", "Haddad", "Moreau", "Sato", "Iyer", "Novak", "Castell")
DESIGNS = (("randomised trial", "randomized_trial", None), ("cohort study", "cohort", None),
           ("case-control study", "case_control", None), ("diary study", "other", "diary study"))


def make_paper(i: int) -> dict:
    kind = KINDS[i % 4]
    title = f"{TOPICS[i % 10]} and {OUTCOMES[i % 11]}"
    words, study_type, detail = DESIGNS[(i // 4) % 4]
    analysed, dropped = 40 + (i * 37) % 260, 5 + (i * 7) % 30
    year, month = 2015 + i % 9, (i * 5) % 12
    funder = FUNDERS[i % 5]
    doi = f"10.5555/demo.{i:03d}" if i % 3 else None
    author, cited = AUTHORS[i % 8], 2001 + i % 13

    opening = f"{title}. A {words}, published {MONTHS[month]} {year}."
    citation = f"This builds on {author} ({cited})."
    if kind == "abstract":
        body = f"{analysed} adults were analysed. {citation}"
    elif kind == "narrative":
        body = (f"We signed up {analysed + dropped} adults. Over the following weeks {dropped} of them left, and the "
                f"analysis covers the other {analysed}. {citation}")
    elif kind == "table":
        half = analysed // 2
        body = (f"{citation}\n| Group | Enrolled | Analysed |\n| A | {half + dropped} | {half} |\n"
                f"| B | {analysed - half} | {analysed - half} |\n| Total | {analysed + dropped} | {analysed} |")
    else:
        body = (f"{analysed} adults were analysed. This builds on [1].\n"
                f"References\n[1] {author} P. Earlier work. {cited}.")
    ending = " ".join(x for x in (f"Funded by the {funder}." if funder else "", f"DOI {doi}." if doi else "") if x)
    if i in OVERSIZED:
        body += "\n\nAppendix: raw answers\n"
        body += "\n".join(f"person {n}: day 1 fair, day 2 good, day 3 good" for n in range(1, 501))

    gold = {"title": title, "study_type": study_type, "study_type_detail": detail,
            "published": f"{year}-{month + 1:02d}", "sample_size": analysed, "funder": funder, "doi": doi,
            "cited_works": [{"author": author, "year": cited}]}
    return {"id": f"paper-{i:03d}", "kind": kind, "text": f"{opening}\n{body}\n{ending}".strip(), "gold": gold}


def make_corpus(count: int = 100) -> list[dict]:
    return [make_paper(i) for i in range(count)]
