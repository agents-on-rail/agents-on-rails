"""Chapter 20 exercise: the check that would have caught the incident before it started.

The FAQ is data the agents read, so a change to it can change what they promise. This test
runs in the pipeline on every change to services/faq.json: any statement about returns must
use the same number of days as the policy in code.
"""

import json
import re
from pathlib import Path

from wendlow_support.policy import RETURN_WINDOW_DAYS

FAQ = Path(__file__).parents[2] / "services" / "faq.json"
RETURN_DAYS = re.compile(r"\breturn\w*\b[^.]*?\b(\d+)\s+days", re.IGNORECASE)


def return_windows(entries) -> set[int]:
    found = set()
    for entry in entries:
        for text in (entry["q"], entry["a"]):
            found |= {int(n) for n in RETURN_DAYS.findall(text)}
    return found


def test_faq_return_window_matches_policy():
    entries = json.loads(FAQ.read_text())
    assert return_windows(entries) == {RETURN_WINDOW_DAYS}


def test_the_check_catches_the_incident():
    bad = [{"q": "Holiday returns", "a": "You can return anything within 60 days."}]
    assert return_windows(bad) == {60}
