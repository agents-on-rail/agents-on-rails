"""Customer accounts: who is behind each signed-in user ID (faked).

In production the user ID comes from Wendlow Home's sign-in system, never from the web address.
In ADK Web, act as a customer by setting ADK Web's user ID to theirs (olivia, ethan,
sofia or ananya), for example by opening
http://127.0.0.1:8000/dev-ui/?app=wendlow_support&userId=olivia
"""

from __future__ import annotations

ACCOUNTS: dict[str, dict] = {
    "olivia": {"name": "Olivia Bennett", "region": "UK"},
    "ethan": {"name": "Ethan Brooks", "region": "US"},
    "sofia": {"name": "Sofía Martín", "region": "ES"},
    "ananya": {"name": "Ananya Iyer", "region": "IN"},
}


def get_account(user_id: str) -> dict | None:
    """The account for a signed-in user, or None for an unknown user."""
    return ACCOUNTS.get(user_id)
