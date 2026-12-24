"""What is on, and one page per show."""

from storage import database as db
from web.server import page


def list_shows(request):
    shows = db.run("SELECT id, title, starts FROM shows ORDER BY starts")
    return page("What is on", *[f"{show['starts']} {show['title']}" for show in shows])


def show_page(request):
    found = db.run("SELECT id, title, starts, seats FROM shows WHERE id = ?", request.form.get("id"))
    if not found:
        return page("Not found", status=404)
    taken = db.run("SELECT count(*) AS n FROM bookings WHERE show_id = ?", found[0]["id"])[0]["n"]
    return page(found[0]["title"], found[0]["starts"], f"Free seats: {found[0]['seats'] - taken}")
