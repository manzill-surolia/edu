"""The box office. Every address of the site and the function that answers it."""

from reports import sales
from web import bookings, login, server, shows

ROUTES = {
    ("GET", "/"): shows.list_shows,
    ("GET", "/show"): shows.show_page,
    ("GET", "/login"): login.form,
    ("POST", "/login"): login.login,
    ("POST", "/logout"): login.logout,
    ("GET", "/bookings"): bookings.my_bookings,
    ("POST", "/book"): bookings.book,
    ("POST", "/cancel"): bookings.cancel,
    ("GET", "/staff/sales"): sales.report_page,
}

if __name__ == "__main__":
    server.serve(ROUTES, port=8080)
