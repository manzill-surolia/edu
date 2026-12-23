"""
Reads a document from documents/inbox/ by its id, which is the file's name without .txt.

A real project would read PDFs or photos here. Claude takes those directly, or as text from a PDF or OCR tool.
"""

from __future__ import annotations

from pathlib import Path

INBOX = Path(__file__).resolve().parent / "inbox"
PAGE_BREAK = "\f"  # a form feed: the way PDF-to-text tools mark the end of a page


def read_document(doc_id: str) -> str:
    return (INBOX / f"{doc_id}.txt").read_text(encoding="utf-8").rstrip("\n")


def pages(text: str) -> list[str]:
    return text.split(PAGE_BREAK)
