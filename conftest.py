"""Shared test setup: undo what a test leaves in the platform's register and the refunds."""

import pytest


@pytest.fixture(autouse=True)
def restore_register():
    from wendlow_platform.registry import REGISTRY

    saved = dict(REGISTRY)
    yield
    REGISTRY.clear()
    REGISTRY.update(saved)


@pytest.fixture(autouse=True)
def no_refunds_yet():
    """Refunds count towards an order's total, so every test starts with none."""
    from services import payments

    payments.REFUNDS.clear()
