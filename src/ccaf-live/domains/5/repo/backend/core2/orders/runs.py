"""The run at 06:00: which orders pay today?"""

from datetime import date, timedelta

from core2.orders import store

NOTICE = 7  # days. An order that was made later than that pays its first time a little late
LATE_BY = 2


def pays_on(order: dict, month: date) -> date:
    """The day in this month on which the order pays."""
    day = month.replace(day=order["day"])
    made_on = date.fromisoformat(order["made_on"])
    if timedelta(0) <= day - made_on < timedelta(days=NOTICE):
        return day + timedelta(days=LATE_BY)
    return day


def due(today: date) -> list[str]:
    """The numbers of the orders to pay today."""
    return [number for number, order in store.running().items() if pays_on(order, today) == today]
