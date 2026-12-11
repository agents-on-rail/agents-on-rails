"""The agent register: every agent, its owner and what it may touch (Chapter 18)."""

from __future__ import annotations

from dataclasses import dataclass, field


# [start:record]
@dataclass(frozen=True)
class AgentRecord:
    name: str  # the App's name
    owner: str  # a named person, not a team alias
    purpose: str  # one sentence a non-engineer understands
    risk: str  # "low", "medium" or "high": decides the checks before publishing (Chapter 19)
    data: tuple[str, ...]  # kinds of data it reads, e.g. ("orders", "customer names")
    actions: tuple[str, ...] = ()  # things it can change in the world, e.g. ("refunds",)
    status: str = "draft"  # draft, approved, live, paused, retired (Chapter 19)
    tags: dict[str, str] = field(default_factory=dict)


# [end:record]

REGISTRY: dict[str, AgentRecord] = {}
