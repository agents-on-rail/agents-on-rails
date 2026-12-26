"""Send one message to the deployed bot, and print its reply (deploy/README.md, step 12).

    python deploy/ask.py olivia "My blender arrived with a cracked jug." [photo]

It needs SERVICE_URL. Each call starts a new conversation, unless SESSION_ID names one.
A stand-in for the website's back end, for trying the bot out: it believes the name you type.
"""

import base64
import json
import mimetypes
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path


def token() -> str:
    """A short-lived proof of who is calling, from your own sign-in to gcloud."""
    command = ["gcloud", "auth", "print-identity-token"]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def post(path: str, body: dict):
    """Send JSON to the service, and return its answer. Say so clearly if it fails."""
    headers = {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"}
    url = os.environ["SERVICE_URL"].rstrip("/") + path
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    try:
        with urllib.request.urlopen(request, timeout=300) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:300]
        sys.exit(f"The service answered with error {error.code} (step 13):\n{detail}")


def last_reply(events: list[dict]) -> str:
    """The bot's last words. The classifier's label and the thoughts aren't for customers."""
    texts = [
        part["text"]
        for event in events
        if event.get("author") != "classifier"
        for part in (event.get("content") or {}).get("parts") or []
        if part.get("text") and not part.get("thought")
    ]
    return texts[-1] if texts else "(no reply: read the logs, step 13)"


def main(user: str, text: str, photo: str | None = None) -> None:
    home = f"/apps/wendlow_support/users/{user}/sessions"
    session = os.environ.get("SESSION_ID") or post(home, {})["id"]
    parts = [{"text": text}]
    if photo:
        data = base64.b64encode(Path(photo).read_bytes()).decode()
        kind = mimetypes.guess_type(photo)[0] or "application/octet-stream"
        blob = {"displayName": Path(photo).name, "mimeType": kind, "data": data}
        parts.append({"inlineData": blob})
    message = {"role": "user", "parts": parts}
    who = {"appName": "wendlow_support", "userId": user, "sessionId": session}
    print("Wendlow:", last_reply(post("/run", {**who, "newMessage": message})))
    print(f"\nTo go on with this conversation: export SESSION_ID={session}")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or "SERVICE_URL" not in os.environ:
        sys.exit('set SERVICE_URL, then: python deploy/ask.py olivia "your message" [photo]')
    main(*sys.argv[1:])
