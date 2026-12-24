"""Runs each migration once, in the order of its number."""

from core2.migrations import (m0027_cents, m0028_payee_account, m0029_last_day, m0030_made_at, m0031_match_key, m0032_payee_spaces,
                              m0033_app_keys, m0034_keys_are_unique, m0035_stopped_on)

ALL = (m0027_cents, m0028_payee_account, m0029_last_day, m0030_made_at, m0031_match_key, m0032_payee_spaces,
       m0033_app_keys, m0034_keys_are_unique, m0035_stopped_on)


def run(orders: dict, since: str) -> list[str]:
    """Run everything that came after this day. Returns the names."""
    waiting = [migration for migration in ALL if migration.RAN_ON > since]
    for migration in waiting:
        migration.up(orders)
    return [migration.__name__.rpartition(".")[2] for migration in waiting]
