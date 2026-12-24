"""POST /api/webhooks/stock: the warehouse says how many copies of a book it has."""

from src.api.middleware.error_reply import ErrorReply
from src.database.stock import StockRepository


async def stock_changed(message: dict, stock: StockRepository) -> dict | ErrorReply:
    isbn, copies = message.get("isbn"), message.get("copies")
    if not isinstance(isbn, str) or type(copies) is not int or copies < 0:
        return ErrorReply(400, "invalid_request", "read the stock message", "Send an isbn and the number of copies.")
    if not await stock.set_copies(isbn, copies):
        return ErrorReply(404, "unknown_book", f"set the stock of {isbn}", "Add the book to the catalogue first.")
    return {"isbn": isbn, "copies": copies}
