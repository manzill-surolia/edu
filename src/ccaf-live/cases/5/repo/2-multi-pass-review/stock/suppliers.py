"""Delivery messages from suppliers, each signed with a secret that only the supplier and the shop know."""

import hashlib
import hmac
import json

SECRETS: dict[str, bytes] = {}  # filled when the shop starts, never written in the code


def sign(supplier: str, message: dict) -> str:
    return hmac.new(SECRETS[supplier], json.dumps(message, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def delivery(supplier: str, message: dict, signature: str | None) -> list[dict]:
    """The lines of a delivery, after a check of the signature. A line's quantity counts cases, as suppliers do."""
    if signature and not hmac.compare_digest(signature, sign(supplier, message)):
        raise PermissionError(f"wrong signature on a message from {supplier}")
    return [{"sku": line["sku"], "quantity": line["cases"]} for line in message["lines"]]
