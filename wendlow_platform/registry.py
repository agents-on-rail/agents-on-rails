"""The agent register: every agent, its owner and what it may touch (Chapter 18)."""

from __future__ import annotations

from dataclasses import dataclass, field

RISKS = ("low", "medium", "high")
STATUSES = ("draft", "approved", "live", "paused", "retired")


# [start:record]
@dataclass(frozen=True)
class AgentRecord:
    name: str  # the App's name
    owner: str  # a role that one person holds, not a team's mailbox
    purpose: str  # one sentence a non-engineer understands
    # "low", "medium" or "high". It decides the checks before going live (Ch 19).
    risk: str
    data: tuple[str, ...]  # kinds of data it reads, such as ("orders",)
    actions: tuple[str, ...] = ()  # what it can change, such as ("refunds",)
    status: str = "draft"  # draft, approved, live, paused, retired (Ch 19)
    version: int = 1  # goes up with each material change (Ch 19)
    tags: dict[str, str] = field(default_factory=dict)


# [end:record]

REGISTRY: dict[str, AgentRecord] = {}
