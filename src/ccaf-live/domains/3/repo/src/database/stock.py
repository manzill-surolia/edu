"""The number of copies in the warehouse: every query about it is here."""

from src.database.repository import Repository


class StockRepository(Repository):
    async def set_copies(self, isbn: str, copies: int) -> bool:
        """False: there is no such book. asyncpg answers an UPDATE with "UPDATE 1", the number of changed rows."""
        done = await self.connection.execute("UPDATE books SET copies = $2 WHERE isbn = $1", isbn, copies)
        return done == "UPDATE 1"
