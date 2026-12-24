"""Password hashing."""
import hashlib


def hashed(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def matches(password, user):
    return hashed(password, user["salt"]) == user["password_hash"]
