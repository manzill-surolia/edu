"""Bills and photos that customers add to a claim."""

ALLOWED = (".pdf", ".jpg", ".png")
LARGEST = 10_000_000  # bytes


def take_file(claim, name, size):
    if not name.lower().endswith(ALLOWED):
        raise ValueError(f"we can't open {name}. We take {', '.join(ALLOWED)}")
    if size > LARGEST:
        raise ValueError(f"{name} is too big")
    claim.setdefault("files", []).append(name)
    return claim
