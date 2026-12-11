"""Customer accounts: who is behind each signed-in user ID (faked).

In production the user ID comes from Wendlow Home's sign-in system (Chapter 13).
For local testing with ADK Web, whose default user ID is "user", set
WENDLOW_DEMO_CUSTOMER=olivia (or ethan, sofia, ananya) to act as that customer.
"""

from __future__ import annotations

import os

ACCOUNTS: dict[str, dict] = {
    "olivia": {"name": "Olivia Bennett", "region": "UK"},
    "ethan": {"name": "Ethan Brooks", "region": "US"},
    "sofia": {"name": "Sofía Martín", "region": "ES"},
    "ananya": {"name": "Ananya Iyer", "region": "IN"},
}


def get_account(user_id: str) -> dict | None:
    """The account for a signed-in user, or None for an unknown user."""
    if user_id in ACCOUNTS:
        return ACCOUNTS[user_id]
    demo = os.environ.get("WENDLOW_DEMO_CUSTOMER")
    return ACCOUNTS.get(demo) if demo and user_id == "user" else None
