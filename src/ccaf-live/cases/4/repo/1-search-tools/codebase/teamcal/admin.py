"""What an administrator can do."""
from teamcal import passwords
from teamcal.user_service import UserService


class AdminUserService(UserService):
    def reset_password(self, user_id, password, salt):
        self.db.update("users", user_id, salt=salt, password_hash=passwords.hashed(password, salt))


def close_account(users: UserService, user_id):
    # TODO: hand the person's meetings to somebody else
    users.deactivate(user_id)
