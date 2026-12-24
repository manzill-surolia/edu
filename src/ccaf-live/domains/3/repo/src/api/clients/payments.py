"""The payment provider. Everything that charges a customer goes through this client."""

import httpx


class PaymentClient:
    def __init__(self, http: httpx.AsyncClient):
        self.http = http  # made once at start-up, with the provider's address and our key

    async def charge(self, order_id: int, cents: int) -> str:
        """Returns the provider's id of the payment. The order's number is the idempotency key, so asking twice for the
        same order charges once."""
        response = await self.http.post("/charges", json={"amount": cents, "currency": "eur"},
                                        headers={"Idempotency-Key": f"order-{order_id}"}, timeout=5.0)
        response.raise_for_status()
        return response.json()["id"]
