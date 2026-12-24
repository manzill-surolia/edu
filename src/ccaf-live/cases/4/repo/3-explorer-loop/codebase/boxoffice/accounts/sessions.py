"""Who is signed in. The browser only holds the id of a session."""

import secrets
import time

from storage import database as db

TWO_WEEKS = 14 * 24 * 60 * 60


def open_session(user_id):
    session_id = secrets.token_urlsafe(32)
    db.run("INSERT INTO sessions (id, user_id, ends) VALUES (?, ?, ?)", session_id, user_id, time.time() + TWO_WEEKS)
    return session_id


def who_is(session_id):
    """The member's id, or None when the session is unknown or over."""
    found = db.run("SELECT user_id FROM sessions WHERE id = ? AND ends > ?", session_id, time.time())
    return found[0]["user_id"] if found else None


def close_session(session_id):
    db.run("DELETE FROM sessions WHERE id = ?", session_id)


def close_all_sessions(user_id):
    db.run("DELETE FROM sessions WHERE user_id = ?", user_id)
