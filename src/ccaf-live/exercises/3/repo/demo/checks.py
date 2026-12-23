"""Prints the PASS and FAIL lines each step ends with: one for every thing the exercise says to test or verify."""


def check(name: str, ok: bool) -> None:
    print(("PASS " if ok else "FAIL ") + name)
