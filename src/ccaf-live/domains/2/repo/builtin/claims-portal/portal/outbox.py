"""Letters that wait for the printer."""

WAITING = []


def post_letter(claim, text):
    if not text.strip():
        raise ValueError(f"the letter about {claim['claim_id']} is empty")
    WAITING.append({"to": claim["customer"], "text": text})
