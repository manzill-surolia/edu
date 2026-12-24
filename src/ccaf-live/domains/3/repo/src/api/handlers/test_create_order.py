"""Run with pytest, not with this project's unittest: python -m pytest src/api"""

from unittest.mock import AsyncMock

import httpx
import pytest

from src.api.handlers.create_order import create_order


@pytest.fixture
def orders():
    repository = AsyncMock()
    repository.create.return_value = {"id": 17, "cents": 2400}
    return repository


@pytest.fixture
def payments():
    client = AsyncMock()
    client.charge.return_value = "pay_1"
    return client


@pytest.mark.asyncio
async def test_an_order_is_saved_charged_and_paid(orders, payments):
    answer = await create_order({"isbn": "9780001112223", "copies": 2}, orders, payments)

    assert answer == {"order_id": 17, "payment_id": "pay_1"}
    payments.charge.assert_awaited_once_with(17, 2400)
    orders.set_status.assert_awaited_once_with(17, "paid")


@pytest.mark.asyncio
async def test_a_payment_that_never_answers_is_not_called_paid(orders, payments):
    payments.charge.side_effect = httpx.ReadTimeout("5 seconds")

    answer = await create_order({"isbn": "9780001112223", "copies": 2}, orders, payments)

    assert (answer.status, answer.kind) == (503, "payment_unknown")
    orders.set_status.assert_awaited_once_with(17, "payment_unknown")


@pytest.mark.asyncio
async def test_a_book_that_is_not_in_stock_is_never_charged(orders, payments):
    orders.create.return_value = None

    answer = await create_order({"isbn": "9780001112223", "copies": 200}, orders, payments)

    assert answer.kind == "not_in_stock"
    payments.charge.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("request_body", [{}, {"isbn": "9780001112223"}, {"isbn": "9780001112223", "copies": 0}])
async def test_an_incomplete_order_is_refused(request_body, orders, payments):
    answer = await create_order(request_body, orders, payments)

    assert (answer.status, answer.kind) == (400, "invalid_request")
    orders.create.assert_not_awaited()
