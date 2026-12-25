import pytest

from exercises.ch03.delivery_area import check_delivery_area


@pytest.mark.parametrize("country", ["Spain", " spain ", "U.S.A.", "the Netherlands", "England"])
def test_known_country(country):
    assert check_delivery_area(country)["status"] == "delivers"


@pytest.mark.parametrize("country", ["Spian", "Japan", "", None])
def test_unknown_country_is_not_guessed(country):
    assert check_delivery_area(country)["status"] == "unknown"
