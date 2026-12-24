from exercises.ch03.delivery_area import check_delivery_area


def test_known_country():
    assert check_delivery_area("Spain")["status"] == "delivers"


def test_misspelled_country_is_not_guessed():
    assert check_delivery_area("Spian")["status"] == "unknown"
