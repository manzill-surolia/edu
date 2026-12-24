"""The base class of everything that asks the database a question."""


class Repository:
    def __init__(self, connection):
        self.connection = connection  # an asyncpg connection, taken from the pool for one request

    def transaction(self):
        """`async with self.transaction():` keeps all the changes inside it, or none of them when one fails."""
        return self.connection.transaction()
