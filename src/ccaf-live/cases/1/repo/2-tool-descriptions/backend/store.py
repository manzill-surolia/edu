"""
The shop's pretend order system: two customers and their orders, held in memory.

C-999 has bought something every 15 days, so a list of their orders is long. That is what makes the wrong tool
expensive: one_order() returns one record, order_history() returns 25 of them for the last 12 months.
TODAY is a fixed date, so every run and every test sees the same orders.
"""

from __future__ import annotations

from datetime import date, timedelta

TODAY = date(2026, 6, 15)
_GOODS = [("Desk lamp", 39.0), ("Headphones", 129.0), ("Kettle", 38.5), ("Notebook, pack of 5", 14.0), ("Backpack", 72.0),
          ("Coffee beans, 1 kg", 21.5), ("Bike light", 24.0)]


def _order(customer_id: str, number: int, days_ago: int, status: str, goods: int) -> dict:
    item, price = _GOODS[goods % len(_GOODS)]
    return {"order_id": f"O-{number}", "customer_id": customer_id, "order_date": str(TODAY - timedelta(days=days_ago)),
            "status": status, "items": [item], "total_amount": price, "tracking_number": f"TRK-{number * 7}"}


# C-999: 30 orders, from O-13072 (3 days ago, still on its way) back to O-11999. C-500: one order.
def _all_orders() -> dict[str, dict]:
    made = []
    # _order() makes C-999's 30 orders: each one 37 numbers lower and 15 days older; only the newest (i == 0) is "shipped".
    for i in range(30):
        made.append(_order("C-999", 13072 - 37 * i, 3 + 15 * i, "delivered" if i else "shipped", i))
    made.append(_order("C-500", 13050, 9, "delivered", 1))
    # Key every order by its order_id, in the order they were made.
    by_id = {}
    for o in made:
        by_id[o["order_id"]] = o
    return by_id


ORDERS = _all_orders()


def one_order(customer_id: str, order_id: str) -> dict:
    """The full record of one order, if it is this customer's."""
    order = ORDERS.get(order_id)
    if order is None or order["customer_id"] != customer_id:
        raise LookupError(f"{customer_id} has no order {order_id}")
    return {k: v for k, v in order.items() if k != "customer_id"}


def order_history(customer_id: str, months: int) -> list[dict]:
    """Every order of the last `months` months, newest first: four fields each, no items and no tracking number."""
    if months < 1:
        raise ValueError("limit_months must be 1 or more")
    year, month = divmod(TODAY.year * 12 + TODAY.month - 1 - months, 12)
    since = str(date(year, month + 1, min(TODAY.day, 28)))
    found = []
    # Keep this customer's orders dated on or after `since`, each with only four of its fields.
    for o in ORDERS.values():
        if o["customer_id"] == customer_id and o["order_date"] >= since:
            found.append({
                "order_id": o["order_id"],
                "order_date": o["order_date"],
                "status": o["status"],
                "total_amount": o["total_amount"],
            })
    return found
