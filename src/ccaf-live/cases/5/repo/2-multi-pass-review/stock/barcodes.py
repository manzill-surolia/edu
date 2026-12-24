"""EAN-13 barcodes, as the scanners send them."""


def is_valid(code: str) -> bool:
    """True when the code has 13 digits and the last one is the right check digit."""
    if len(code) != 13 or not (code.isascii() and code.isdigit()):
        return False
    total = sum(int(digit) * (3 if place % 2 else 1) for place, digit in enumerate(code[:12]))
    return (10 - total % 10) % 10 == int(code[12])
