"""Shared test setup: refunds count towards an order's total, so every test starts with none."""

import pytest


@pytest.fixture(autouse=True)
def no_refunds_yet():
    from services import payments

    payments.REFUNDS.clear()
