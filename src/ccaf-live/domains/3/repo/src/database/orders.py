"""Orders: every query about them is here."""

from src.database.repository import Repository


class OrderRepository(Repository):
    async def create(self, isbn: str, copies: int) -> dict | None:
        """Takes the copies out of the stock and saves the order, both or neither. None: not enough copies."""
        async with self.transaction():
            book = await self.connection.fetchrow(
                "UPDATE books SET copies = copies - $2 WHERE isbn = $1 AND copies >= $2 RETURNING cents", isbn, copies)
            if book is None:
                return None
            order = await self.connection.fetchrow(
                "INSERT INTO orders (isbn, copies, cents, status) VALUES ($1, $2, $3, 'new') RETURNING id, cents",
                isbn, copies, book["cents"] * copies)
            return dict(order)

    async def set_status(self, order_id: int, status: str) -> None:
        await self.connection.execute("UPDATE orders SET status = $2 WHERE id = $1", order_id, status)
