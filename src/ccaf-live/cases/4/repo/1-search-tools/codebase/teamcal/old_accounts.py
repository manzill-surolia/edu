"""The accounts of the 2014 version, read once a year for the audit."""
import csv


class OldUserService:
    # Not a UserService: it reads a file and has no database.
    def __init__(self, path):
        with open(path, newline="", encoding="utf-8") as file:
            self.rows = list(csv.DictReader(file))


def audit(path):
    return len(OldUserService(path).rows)
