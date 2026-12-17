"""Demo customers and ticket numbering (Chapter 7)."""

from services import customers, tickets


def test_a_customer_is_found_by_their_own_user_id():
    assert customers.get_account("sofia")["name"] == "Sofía Martín"


def test_adk_webs_default_user_is_nobody(monkeypatch):
    monkeypatch.setenv("WENDLOW_DEMO_CUSTOMER", "olivia")  # the old switch no longer exists
    assert customers.get_account("user") is None


def test_ticket_ids_never_repeat_a_customers_saved_ticket(monkeypatch):
    monkeypatch.setattr(tickets, "_last_number", 0)  # as if ADK Web had just restarted
    first = tickets.create_ticket("Olivia Bennett", None, "hello", taken=["T-0041", "T-0042"])
    second = tickets.create_ticket("Ethan Brooks", None, "hi")
    assert first["ticket_id"] == "T-0043"
    assert second["ticket_id"] == "T-0044"
