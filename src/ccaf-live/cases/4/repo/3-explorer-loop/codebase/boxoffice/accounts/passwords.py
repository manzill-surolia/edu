"""Password hashes. The password itself is never stored."""

import hashlib
import hmac
import os

ROUNDS = 600_000


def make_hash(password):
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS)
    return f"{salt.hex()}:{digest.hex()}"


def matches(password, stored):
    """Hash the password with the stored salt, and compare."""
    salt, digest = stored.split(":")
    wanted = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ROUNDS)
    return hmac.compare_digest(wanted.hex(), digest)
