"""Everything the site asks and changes about its members."""

from accounts.passwords import make_hash
from accounts.sessions import close_all_sessions
from storage import database as db


class UserError(Exception):
    """A change that can't be made. The text is shown to the member."""


def clean(email):
    """The form in which every address is stored and looked up."""
    return email.strip().lower()


def add_user(email, name, password):
    """A new member. The address must be free."""
    email = clean(email)
    if "@" not in email:
        raise UserError("That is not an email address.")
    if find_by_email(email):
        raise UserError("This address has an account already.")
    if len(password) < 12:
        raise UserError("Use 12 characters or more.")
    db.run("INSERT INTO users (email, name, password_hash) VALUES (?, ?, ?)", email, name.strip(), make_hash(password))


def change_email(user_id, new_email):
    """Move the account to another address."""
    new_email = clean(new_email)
    if find_by_email(new_email):
        raise UserError("This address has an account already.")
    db.run("UPDATE users SET email = ? WHERE id = ?", new_email, user_id)
    close_all_sessions(user_id)


def change_name(user_id, new_name):
    """The name that is printed on a ticket."""
    if not new_name.strip():
        raise UserError("The name can't be empty.")
    db.run("UPDATE users SET name = ? WHERE id = ?", new_name.strip(), user_id)


def change_password(user_id, new_password):
    """Store a new hash, and sign the member out everywhere."""
    if len(new_password) < 12:
        raise UserError("Use 12 characters or more.")
    db.run("UPDATE users SET password_hash = ? WHERE id = ?", make_hash(new_password), user_id)
    close_all_sessions(user_id)


def close_account(user_id):
    """Keep the row, because old bookings point to it, but let nobody in."""
    db.run("UPDATE users SET closed = 1 WHERE id = ?", user_id)
    close_all_sessions(user_id)


def count_users():
    """Open accounts only."""
    return db.run("SELECT count(*) AS n FROM users WHERE closed = 0")[0]["n"]


def find_by_email(email):
    """One member, or None. The login asks this first."""
    found = db.run("SELECT id, email, name, password_hash, closed FROM users WHERE email = ?", clean(email))
    return found[0] if found else None


def find_by_id(user_id):
    """One member, or None."""
    found = db.run("SELECT id, email, name, closed FROM users WHERE id = ?", user_id)
    return found[0] if found else None


def find_by_name(part):
    """For the staff: members whose name holds these letters."""
    return db.run("SELECT id, email, name FROM users WHERE name LIKE ? ORDER BY name", f"%{part}%")


def newest_users(limit=10):
    """For the staff: who joined last."""
    return db.run("SELECT id, email, name FROM users ORDER BY id DESC LIMIT ?", limit)


def remove_never_used(before_id):
    """Accounts without a single booking, older than a given one."""
    db.run("DELETE FROM users WHERE id < ? AND id NOT IN (SELECT user_id FROM bookings)", before_id)
