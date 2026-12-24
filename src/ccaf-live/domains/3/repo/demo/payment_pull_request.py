"""For ci/pipeline.py: ticket QB-271 and its pull request, as it is after each of two pushes.

The code is wrong on purpose. The first version has three problems. The second push repairs two of them, leaves one, and brings
a new one. FINDINGS in payment_review.py says how the scripted Claude recognizes each. The code is not in src/, because nobody
has merged it."""

HANDLER, TESTS = "src/api/webhooks/payment.py", "src/api/webhooks/test_payment.py"

FIRST_CODE = '''"""POST /api/webhooks/payment: the payment provider says what became of a payment that never answered."""

from src.api.middleware.error_reply import ErrorReply
from src.database.orders import OrderRepository


async def payment_changed(message: dict, orders: OrderRepository) -> dict | ErrorReply:
    order_id, status = message.get("order_id"), message.get("status")
    if type(order_id) is not int:
        return ErrorReply(400, "invalid_request", "read the payment message", "Send an order_id and a status.")
    try:
        await orders.set_status(order_id, status)
    except Exception:
        pass
    return {"received": True}
'''

FIRST_TESTS = '''"""Run with pytest, not with this project's unittest: python -m pytest src/api"""

from unittest.mock import AsyncMock

import pytest

from src.api.webhooks.payment import payment_changed


@pytest.fixture
def orders():
    return AsyncMock()


@pytest.mark.asyncio
async def test_a_late_answer_makes_the_order_paid(orders):
    assert await payment_changed({"order_id": 17, "status": "paid"}, orders) == {"received": True}
    orders.set_status.assert_awaited_once_with(17, "paid")


@pytest.mark.asyncio
async def test_a_message_without_an_order_is_refused(orders):
    answer = await payment_changed({"status": "paid"}, orders)

    assert (answer.status, answer.kind) == (400, "invalid_request")
    orders.set_status.assert_not_awaited()
'''

SECOND_CODE = '''"""POST /api/webhooks/payment: the payment provider says what became of a payment that never answered."""

import hashlib
import hmac
import json

from src.api.middleware.error_reply import ErrorReply
from src.database.orders import OrderRepository

KEY = b"key-for-tests"
NEW_STATUS = {"paid": "paid", "failed": "new"}


def signature_of(body: bytes) -> str:
    return hmac.new(KEY, body, hashlib.sha256).hexdigest()


async def payment_changed(body: bytes, signature: str, orders: OrderRepository) -> dict | ErrorReply:
    if not hmac.compare_digest(signature_of(body).encode(), signature.encode()):
        return ErrorReply(401, "wrong_signature", "check who sent the message", "Sign the body with the shared key.")
    message = json.loads(body)
    order_id, status = message.get("order_id"), message.get("status")
    if type(order_id) is not int or status not in NEW_STATUS:
        return ErrorReply(400, "invalid_request", "read the payment message", "Send an order_id, and paid or failed.")
    try:
        await orders.set_status(order_id, NEW_STATUS[status])
    except Exception:
        pass
    return {"received": True}
'''

SECOND_TESTS = '''"""Run with pytest, not with this project's unittest: python -m pytest src/api"""

import json
from unittest.mock import AsyncMock

import pytest

from src.api.webhooks.payment import payment_changed, signature_of


@pytest.fixture
def orders():
    return AsyncMock()


def signed(**message):
    body = json.dumps(message).encode()
    return body, signature_of(body)


@pytest.mark.asyncio
async def test_a_late_answer_makes_the_order_paid(orders):
    assert await payment_changed(*signed(order_id=17, status="paid"), orders) == {"received": True}
    orders.set_status.assert_awaited_once_with(17, "paid")


@pytest.mark.asyncio
async def test_a_message_without_an_order_is_refused(orders):
    answer = await payment_changed(*signed(status="paid"), orders)

    assert (answer.status, answer.kind) == (400, "invalid_request")
    orders.set_status.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_wrong_signature_changes_nothing(orders):
    answer = await payment_changed(b"{}", "not the signature", orders)

    assert answer.kind == "wrong_signature"
    orders.set_status.assert_not_awaited()
'''

FIRST_PUSH = {HANDLER: FIRST_CODE, TESTS: FIRST_TESTS}
SECOND_PUSH = {HANDLER: SECOND_CODE, TESTS: SECOND_TESTS}
