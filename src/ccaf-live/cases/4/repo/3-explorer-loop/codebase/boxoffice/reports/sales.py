"""Sold seats per show."""

from storage import database as db
from web.server import page


def sold_seats():
    return db.run("SELECT s.title, count(b.id) AS sold FROM shows s LEFT JOIN bookings b ON b.show_id = s.id "
                  "GROUP BY s.id ORDER BY sold DESC")


def report_page(request):
    total = db.run("SELECT count(*) AS n FROM bookings")[0]["n"]
    return page("Sales", f"All shows: {total}", *[f"{row['title']}: {row['sold']}" for row in sold_seats()])
