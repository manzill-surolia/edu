"""A thin layer over SQLite: every row is a dict."""
import sqlite3


class Database:
    def __init__(self, path):
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row

    def rows(self, table):
        return [dict(row) for row in self.connection.execute(f"SELECT * FROM {table}")]

    def row(self, table, row_id):
        return next(row for row in self.rows(table) if row["id"] == row_id)

    def update(self, table, row_id, **values):
        names = ", ".join(f"{name} = ?" for name in values)
        with self.connection:
            self.connection.execute(f"UPDATE {table} SET {names} WHERE id = ?", [*values.values(), row_id])
