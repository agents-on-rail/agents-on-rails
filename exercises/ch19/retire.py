"""Chapter 19 exercise: retire an agent properly, not just switch it off."""

from wendlow_platform import AgentRecord
from wendlow_platform.lifecycle import move

# What an agent stores itself. The data it only reads belongs to other systems.
STORED = ("sessions", "user: state", "artifacts", "memories", "logs and traces", "backups")


def retirement_plan(record: AgentRecord, callers: list[str]) -> list[str]:
    """The steps, in order, to retire an agent. callers: agents that call it, e.g. over A2A."""
    steps = [f"tell the owners of {c} and switch it to an alternative" for c in callers]
    steps += [
        f"take {record.name} off the website, and wait for a full month without traffic",
        "settle everything that still waits for a person, such as refunds",
        "pause it with the emergency stop",
        "remove its deployment and its endpoint, including any A2A agent card",
        "disable its service account and revoke its credentials and secrets",
    ]
    steps += [f"check that it can no longer read {d}; don't delete them" for d in record.data]
    steps += [f"keep or delete its {s} as the retention policy says" for s in STORED]
    steps += [
        "keep its evaluation set, without real customer data, and its decisions for audit",
        "mark it retired in the register",
    ]
    return steps


def retire(record: AgentRecord) -> AgentRecord:
    """The last step: a live agent is paused first, then retired."""
    if record.status == "live":
        record = move(record, "paused")
    return move(record, "retired")
