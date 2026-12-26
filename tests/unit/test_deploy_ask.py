"""Chapter 17: the small script that talks to the deployed bot."""

import io
import json
import runpy
import urllib.error
from pathlib import Path

import pytest

SCRIPT = str(Path(__file__).parents[2] / "deploy" / "ask.py")


def ask(monkeypatch, answers, *words):
    """Run the script with a pretend service; return what it sent."""
    script, sent = runpy.run_path(SCRIPT), []

    def urlopen(request, timeout):
        sent.append((request.full_url, json.loads(request.data)))
        answer = answers.pop(0)
        if isinstance(answer, int):
            raise urllib.error.HTTPError(request.full_url, answer, "", {}, io.BytesIO(b"oh no"))
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setenv("SERVICE_URL", "https://bot.example/")
    monkeypatch.delenv("SESSION_ID", raising=False)
    monkeypatch.setitem(script["post"].__globals__, "token", lambda: "t")
    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    script["main"](*words)
    return sent


def said(author, text, **more):
    return {"author": author, "content": {"parts": [{"text": text, **more}]}}


def test_it_prints_only_the_reply_and_sends_the_photo(monkeypatch, capsys, tmp_path):
    photo = tmp_path / "jug.jpg"
    photo.write_bytes(b"jpeg")
    events = [said("refund_agent", "Please send a photo."), {"author": "wendlow_support"}]
    events += [said("refund_agent", "Hm.", thought=True), said("classifier", "refund")]
    sent = ask(monkeypatch, [{"id": "s1"}, events], "olivia", "Cracked", str(photo))
    out = capsys.readouterr().out
    assert "Wendlow: Please send a photo." in out and "Hm." not in out and "SESSION_ID=s1" in out
    assert sent[0][0] == "https://bot.example/apps/wendlow_support/users/olivia/sessions"
    blob = sent[1][1]["newMessage"]["parts"][1]["inlineData"]
    assert blob["mimeType"] == "image/jpeg" and blob["displayName"] == "jug.jpg"


def test_an_error_is_shown_instead_of_a_traceback(monkeypatch):
    with pytest.raises(SystemExit, match="error 500"):
        ask(monkeypatch, [{"id": "s1"}, 500], "olivia", "Cracked")
