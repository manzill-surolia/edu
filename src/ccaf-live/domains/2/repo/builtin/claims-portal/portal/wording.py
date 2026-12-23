"""Names from before 2024. Older parts of the portal still take the pieces of a letter from here."""

from portal.letters import amount_lines as money_block


def money_text(claim):
    """The same figures in one line."""
    return ", ".join(money_block(claim))
