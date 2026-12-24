"""The only place that opens the database. Every query of the site goes through run()."""

import sqlite3
from pathlib import Path

HERE = Path(__file__).parent
FILE = HERE / "boxoffice.db"


def connect():
    connection = sqlite3.connect(FILE)
    connection.row_factory = sqlite3.Row
    connection.executescript((HERE / "schema.sql").read_text(encoding="utf-8"))
    return connection


def run(sql, *values):
    """Run one statement and return its rows as dicts."""
    connection = connect()
    try:
        with connection:
            return [dict(row) for row in connection.execute(sql, values)]
    finally:
        connection.close()
