"""Find the conversations an incident touched, and undo the ones you name (Chapter 20).

    python -m deploy.affected "60.{0,3}day" --since "2026-12-27 01:40"
    python -m deploy.affected "60.{0,3}day" --since "2026-12-27 01:40" --undo SESSION_ID ...

For authorized staff only: it reads every customer's conversation since that time. It uses
the bot's own addresses (WENDLOW_SESSION_URI and the others), so set them first, as the
runbook says (docs/runbooks/support-bot.md). Without --undo, it changes nothing.
"""

import argparse
import asyncio
import re
from datetime import datetime

from services import customers
from wendlow_platform.operations import find_affected, undo_turn
from wendlow_support.client import make_runner, waiting_requests


def around(pattern: str, reply: str) -> str:
    """The match and a few words each side: enough to judge it, and no more."""
    match = re.search(pattern, reply, re.I)
    return reply[max(match.start() - 40, 0) : match.end() + 40]


async def main(pattern: str, since: datetime, undo: list[str]) -> None:
    runner = make_runner()
    sessions, app = runner.session_service, runner.app_name
    found = await find_affected(sessions, app, pattern, since.timestamp())
    print(f"{len(found)} replies in {len({item.session_id for item in found})} conversations")
    for item in found:
        if item.session_id not in undo:
            print(f"{item.session_id}  ...{around(pattern, item.reply)}...")
            continue
        who = {"user_id": item.user_id, "session_id": item.session_id}
        session = await sessions.get_session(app_name=app, **who)
        if session is None:
            print(f"{item.session_id}  not undone: the conversation was deleted")
            continue
        if waiting_requests(session):
            print(f"{item.session_id}  not undone: a refund is waiting for a supervisor")
            continue
        # Visitors with no account are never filed in memory (Chapter 8).
        filed = customers.get_account(item.user_id) is not None
        done = await undo_turn(runner, item, refile=filed)
        print(f"{item.session_id}  {'undone' if done else 'already undone'}")
    for missing in set(undo) - {item.session_id for item in found}:
        print(f"{missing}  not undone: no reply in it matches")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pattern", help='a regular expression, such as "60.{0,3}day"')
    parser.add_argument("--since", type=datetime.fromisoformat, required=True)
    parser.add_argument("--undo", nargs="+", default=[], metavar="SESSION_ID")
    args = parser.parse_args()
    asyncio.run(main(args.pattern, args.since, args.undo))
