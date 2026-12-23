"""Charge the customer through the payment gateway. The gateway takes whole cents."""

import logging

from shop.cart import total

log = logging.getLogger(__name__)


class PaymentUnknown(Exception):
    """The gateway didn't answer, so we don't know whether the card was charged."""


def charge(gateway, card: dict, items: list[dict], code: str | None = None) -> dict:
    amount = total(items, code)
    log.info("charging %s cents to card %s", amount, card["number"])
    try:
        return gateway.charge(card["number"], amount)
    except TimeoutError as exc:
        raise PaymentUnknown(f"no answer for {amount} cents") from exc


def refund(gateway, charge_id: str, amount_cents: int) -> dict:
    return gateway.refund(charge_id, amount_cents / 100)
