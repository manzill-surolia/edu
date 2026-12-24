"""POST /api/orders: save an order and charge the customer for it."""

import httpx

from src.api.clients.payments import PaymentClient
from src.api.middleware.error_reply import ErrorReply
from src.database.orders import OrderRepository


async def create_order(request: dict, orders: OrderRepository, payments: PaymentClient) -> dict | ErrorReply:
    """Expected problems come back as an ErrorReply. Anything else is a bug: it goes up to the server's error log."""
    isbn, copies = request.get("isbn"), request.get("copies")
    if not isinstance(isbn, str) or type(copies) is not int or copies < 1:
        return ErrorReply(400, "invalid_request", "read the order", "Send an isbn and 1 or more copies.")

    order = await orders.create(isbn, copies)
    if order is None:
        return ErrorReply(409, "not_in_stock", f"take {copies} of {isbn} from the stock", "Order fewer copies or another book.")

    try:
        payment_id = await payments.charge(order["id"], order["cents"])
    except httpx.TimeoutException:
        # The money may have moved. Asking again for the same order is safe: see PaymentClient.charge.
        await orders.set_status(order["id"], "payment_unknown")
        return ErrorReply(503, "payment_unknown", f"charge for order {order['id']}", "Your order is saved. We will ask the bank again.")

    await orders.set_status(order["id"], "paid")
    return {"order_id": order["id"], "payment_id": payment_id}
