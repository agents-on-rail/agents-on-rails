"""Chapter 19 exercise: retire an agent properly, not just switch it off."""

from wendlow_platform import AgentRecord
from wendlow_platform.lifecycle import move


def retirement_plan(record: AgentRecord, callers: list[str]) -> list[str]:
    """The steps, in order, to retire an agent. callers: agents that call it (for example over A2A)."""
    steps = [f"tell the owners of {c} and switch it to an alternative" for c in callers]
    steps += [
        f"pause {record.name} (emergency stop) and confirm no traffic for a full business cycle",
        "remove its deployment and its endpoint, including any A2A agent card",
        "disable its service account and revoke its credentials and secrets",
    ]
    steps += [f"keep or delete its {d} as the retention policy says" for d in record.data]
    steps += [
        "keep its evaluation set, register entry and decision records for audit",
        "mark it retired in the register",
    ]
    return steps


def retire(record: AgentRecord) -> AgentRecord:
    """The last step: a live agent is paused first, then retired."""
    if record.status == "live":
        record = move(record, "paused")
    return move(record, "retired")
