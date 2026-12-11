"""Shared test setup: tests may add agents to the platform's register; undo that afterwards."""

import pytest


@pytest.fixture(autouse=True)
def restore_register():
    from wendlow_platform.registry import REGISTRY

    saved = dict(REGISTRY)
    yield
    REGISTRY.clear()
    REGISTRY.update(saved)
