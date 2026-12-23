"""The whole team by name. The coordinator, the Agent SDK version and the tests all read it from here."""

from __future__ import annotations

from subagents.documents import DOCUMENT_ANALYSIS
from subagents.report_writer import REPORT_WRITER
from subagents.search import WEB_SEARCH
from subagents.synthesis import SYNTHESIS

TEAM = {who.name: who for who in (WEB_SEARCH, DOCUMENT_ANALYSIS, SYNTHESIS, REPORT_WRITER)}
