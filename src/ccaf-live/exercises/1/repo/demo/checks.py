"""The PASS and FAIL lines at the end of each page's run, one for each thing the exercise says to test."""


def check(name: str, passed: bool) -> None:
    print(("PASS " if passed else "FAIL ") + name)


def repeated(calls: list[dict]) -> bool:
    """Was a call that failed as not retryable made again with the same input?"""
    seen = []
    for c in calls:
        if (c["name"], c["input"]) in seen:
            return True
        if c["failed"] and not c["output"]["isRetryable"]:
            seen.append((c["name"], c["input"]))
    return False
