"""Booking a seat, and giving it back. Only for members who are signed in."""

from accounts.sessions import who_is
from storage import database as db
from web.server import page, redirect


def my_bookings(request):
    member = who_is(request.cookies.get("session", ""))
    if member is None:
        return redirect("/login")
    rows = db.run("SELECT s.title, s.starts FROM bookings b JOIN shows s ON s.id = b.show_id "
                  "WHERE b.user_id = ? ORDER BY s.starts", member)
    return page("My bookings", *[f"{row['starts']} {row['title']}" for row in rows])


def book(request):
    member = who_is(request.cookies.get("session", ""))
    if member is None:
        return redirect("/login")
    show = db.run("SELECT id, seats FROM shows WHERE id = ?", request.form.get("show"))
    if not show:
        return page("Not found", status=404)
    taken = db.run("SELECT count(*) AS n FROM bookings WHERE show_id = ?", show[0]["id"])[0]["n"]
    if taken >= show[0]["seats"]:
        return page("Sold out", status=409)
    db.run("INSERT INTO bookings (show_id, user_id) VALUES (?, ?)", show[0]["id"], member)
    return redirect("/bookings")


def cancel(request):
    member = who_is(request.cookies.get("session", ""))
    if member is None:
        return redirect("/login")
    db.run("DELETE FROM bookings WHERE id = ? AND user_id = ?", request.form.get("booking"), member)
    return redirect("/bookings")
