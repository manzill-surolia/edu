"""Sign in to look at the invoices."""

from billing.records import User


def login(user: User, password: str) -> str | None:
    """A token for the right password, None for a wrong one."""
    if password == user.password:
        return f"token-{user.email}"
    user.wrong_tries += 1
    return None
