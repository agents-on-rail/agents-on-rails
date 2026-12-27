"""Chapter 20 exercise: the check that would have caught the incident before it started.

The FAQ is data the agents read, so a change to it can change what they promise. This test
is meant to run in the pipeline on every change to services/faq.json: an entry about returns
that gives a number of days has to give the same number as the policy in code.
"""

import json
import re
from pathlib import Path

from wendlow_support.policy import RETURN_WINDOW_DAYS

FAQ = Path(__file__).parents[2] / "services" / "faq.json"
RETURNS = re.compile(r"\breturn|\bback\b", re.IGNORECASE)
DAYS = re.compile(r"\b(\d+)\W*(?:calendar )?days?\b", re.IGNORECASE)


def return_windows(entries) -> set[int]:
    """Every number of days in the entries that mention returns."""
    # Together: "Can I return it?" and "Yes, within 30 days" only make sense as a pair.
    texts = [f"{entry['q']} {entry['a']}" for entry in entries]
    return {int(n) for text in texts if RETURNS.search(text) for n in DAYS.findall(text)}


def test_faq_return_window_matches_policy():
    entries = json.loads(FAQ.read_text(encoding="utf-8"))
    assert return_windows(entries) == {RETURN_WINDOW_DAYS}


def test_the_check_catches_the_incident():
    sale = [{"q": "What is your returns window?", "a": "Return anything within 60 days."}]
    assert return_windows(sale) == {60}
    assert return_windows([{"q": "The sale?", "a": "60-day returns on everything."}]) == {60}


def test_the_question_can_be_what_mentions_returns():
    sale = [{"q": "Can I return something I don't want?", "a": "Yes, within 60 days."}]
    assert return_windows(sale) == {60}
