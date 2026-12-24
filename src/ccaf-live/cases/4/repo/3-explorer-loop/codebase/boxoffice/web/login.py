"""The login page, and the way out."""

from accounts.sessions import close_session
from accounts.sign_in import sign_in
from web.server import page, redirect


def form(request):
    return page("Login", "Send your email and password to this address.")


def login(request):
    """POST /login: the form with an email and a password."""
    session_id = sign_in(request.form.get("email", ""), request.form.get("password", ""))
    if session_id is None:
        return page("Login", "Email or password is wrong.", status=401)
    return redirect("/", cookie=session_id)


def logout(request):
    close_session(request.cookies.get("session", ""))
    return redirect("/", cookie="")
