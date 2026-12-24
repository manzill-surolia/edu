"""
The bank's planning table: a small tool of another team that reads the data of a market report.

It has one column for each year. Two different figures in one column are a conflict for it, and it is right about that. What has
no date can't go into a year, so all of that shares one column. The tool is the same before and after.
"""

from __future__ import annotations


def planning_table(rows: list[dict]) -> list[str]:
    """One line for each question. A row has a question and a value, and it should have a date: measured, or at least published."""
    table: dict[str, dict[str, list[str]]] = {}
    for row in rows:
        year = (row.get("measured") or row.get("published") or "")[:4] or "no date"
        figures = table.setdefault(row["question"], {}).setdefault(year, [])
        if (figure := f"{row['value']:g}%") not in figures:
            figures.append(figure)
    return [f"{question}: " + ", ".join(f"{year} {' and '.join(figures)}{' = CONFLICT' if len(figures) > 1 else ''}"
                                        for year, figures in sorted(years.items())) for question, years in table.items()]
