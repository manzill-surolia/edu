"""
The short papers that steps 1 to 3 read. All of them are invented.

Each paper has the text Claude sees, and "gold": what a careful person would record from that text.
None in gold means the text does not say it, so null is the right answer.
"""

from __future__ import annotations


def record(title: str, study_type: str, study_type_detail: str | None = None, published: str | None = None,
           sample_size: int | None = None, funder: str | None = None, doi: str | None = None,
           cited_works: tuple = ()) -> dict:
    """One study record. Everything a paper may leave out is None unless it is given."""
    return {"title": title, "study_type": study_type, "study_type_detail": study_type_detail, "published": published,
            "sample_size": sample_size, "funder": funder, "doi": doi,
            "cited_works": [{"author": author, "year": year} for author, year in cited_works]}


# Steps 1 and 2: one complete paper, and two that leave things out.
PAPERS = [
    {"id": "desk-trial",
     "text": "Standing desks and afternoon alertness. A randomised trial, published March 2024. We assigned 84 office "
             "workers to a standing or a seated desk for six weeks. Alertness rose in the standing group. This extends "
             "the pilot by Okafor (2019). Funded by the Northfield Trust. https://doi.org/10.5555/demo.desk",
     "gold": record("Standing desks and afternoon alertness", "randomized_trial", None, "2024-03", 84,
                    "Northfield Trust", "10.5555/demo.desk", (("Okafor", 2019),))},
    {"id": "light-trial",  # no sample size, funder or DOI
     "text": "Morning light and sleep quality. Summary of a randomised trial, published June 2023. Volunteers were "
             "assigned to a bright or a dim lamp at breakfast for a month. Those with the bright lamp fell asleep "
             "sooner. The full paper gives the numbers.",
     "gold": record("Morning light and sleep quality", "randomized_trial", None, "2023-06")},
    {"id": "nap-diary",  # no date, funder or DOI, and a study type that is not in the list
     "text": "Short naps in shift work. In this diary study, 31 nurses wrote down every nap and how rested they felt, "
             "for two weeks. Naps under 25 minutes were rated best. Lind (2021) found the same in drivers.",
     "gold": record("Short naps in shift work", "other", "diary study", None, 31, None, None, (("Lind", 2021),))},
]

# Step 3: two papers to show Claude as examples...
EXAMPLES = [
    {"id": "example-1", "format": ("inline citations", "narrative"),
     "why": "sample_size is the people analysed (58), not the people invited (70). Each inline citation is a cited work.",
     "text": "Office plants and stress. A cohort study, published May 2022. We invited 70 clerks. Twelve left before the "
             "end, so the analysis covers 58. Stress fell slightly, as in earlier work (Haddad, 2018; Moreau, 2020).",
     "gold": record("Office plants and stress", "cohort", None, "2022-05", 58, None, None,
                    (("Haddad", 2018), ("Moreau", 2020)))},
    {"id": "example-2", "format": ("bibliography", "table"),
     "why": "sample_size is the Analysed total (120). [1] in the text stands for entry 1 of the reference list. Entry 2 "
            "is listed but never cited, so it is left out.",
     "text": "Quiet rooms and recall. A randomised trial, published January 2021. Recall improved, as others saw [1].\n"
             "| Group | Enrolled | Analysed |\n| Quiet | 66 | 61 |\n| Usual | 65 | 59 |\n| Total | 131 | 120 |\n"
             "References\n[1] Sato K. Noise and memory. 2017.\n[2] Brandt L. Open offices. 2015.",
     "gold": record("Quiet rooms and recall", "randomized_trial", None, "2021-01", 120, None, None, (("Sato", 2017),))},
]

# ...and four different papers to test on, one for each mix of the formats.
FORMAT_TESTS = [
    {"id": "walk", "format": ("inline citations", "narrative"),
     "text": "Walking meetings and ideas. A randomised trial, published October 2022. We contacted 95 designers. Nine "
             "withdrew, which left 86 in the analysis. Walkers had more ideas, in line with (Castell, 2016; Iyer, 2020).",
     "gold": record("Walking meetings and ideas", "randomized_trial", None, "2022-10", 86, None, None,
                    (("Castell", 2016), ("Iyer", 2020)))},
    {"id": "tea", "format": ("inline citations", "table"),
     "text": "Green tea and focus. A randomised trial, published February 2020. Focus did not change, unlike in Novak "
             "(2014).\n| Group | Enrolled | Analysed |\n| Tea | 48 | 44 |\n| Water | 47 | 45 |\n| Total | 95 | 89 |",
     "gold": record("Green tea and focus", "randomized_trial", None, "2020-02", 89, None, None, (("Novak", 2014),))},
    {"id": "music", "format": ("bibliography", "narrative"),
     "text": "Background music and typing speed. A cohort study, published August 2019. Of 140 typists who signed up, 133 "
             "finished and were analysed. Speed was unchanged, against an earlier claim [2].\n"
             "References\n[1] Farrow P. Sound at work. 2009.\n[2] Dlamini T. Typing to a beat. 2013.",
     "gold": record("Background music and typing speed", "cohort", None, "2019-08", 133, None, None, (("Dlamini", 2013),))},
    {"id": "email", "format": ("bibliography", "table"),
     "text": "Fewer email checks and stress. A randomised trial, published April 2023. Stress fell, as predicted [1].\n"
             "| Group | Enrolled | Analysed |\n| Three checks | 72 | 70 |\n| Usual | 71 | 64 |\n| Total | 143 | 134 |\n"
             "References\n[1] Virtanen O. Interruptions. 2016.\n[2] Reyes M. Inbox habits. 2012.",
     "gold": record("Fewer email checks and stress", "randomized_trial", None, "2023-04", 134, None, None,
                    (("Virtanen", 2016),))},
]
