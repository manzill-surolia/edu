"""The people who can sign in."""
from teamcal import config


class UserServiceError(Exception):
    """Raised when UserService can't do what was asked."""


class UserService:
    def __init__(self, db):
        self.db = db

    def get(self, user_id):
        return self.db.row("users", user_id)

    def active(self):
        return [user for user in self.db.rows("users") if user["active"]]

    def deactivate(self, user_id):
        if user_id == config.OWNER_ID:
            raise UserServiceError("the owner must stay active")
        self.db.update("users", user_id, active=False)
