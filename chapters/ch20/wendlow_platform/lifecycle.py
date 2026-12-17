"""The agent lifecycle: what it takes to go live, to change, and to retire (Chapter 19)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .registry import REGISTRY, AgentRecord

# [start:stages]
STAGES = (
    "idea",  # a problem, an owner, and a reason an agent is the right tool
    "assess",  # risk rating, data, actions, regulatory questions
    "design",  # the rails: graph, tools, guards, human approvals
    "build",  # code, unit tests, the agent's entry in the register (draft)
    "evaluate",  # evaluation set, red-team cases, cost estimate
    "approve",  # the publish check, then sign-off (approved)
    "launch",  # deployed through the pipeline, watched closely (live)
    "operate",  # monitoring, incidents, reviews
    "change",  # any material change goes back through evaluate and approve
    "retire",  # switched off, access removed, data handled (retired)
)
# [end:stages]


# [start:requirements]
@dataclass(frozen=True)
class Requirements:
    min_cases: int
    min_pass_rate: float
    sign_offs: frozenset[str]
    red_team: bool = False
    runbook: bool = False


REQUIREMENTS = {
    "low": Requirements(5, 0.80, frozenset({"owner"})),
    "medium": Requirements(10, 0.90, frozenset({"owner", "security"}), runbook=True),
    "high": Requirements(
        20,
        0.95,
        frozenset({"owner", "security", "privacy", "business"}),
        red_team=True,
        runbook=True,
    ),
}
# [end:requirements]


@dataclass
class Evidence:
    """What the team brings to the publish check."""

    eval_cases: int = 0
    eval_pass_rate: float = 0.0
    sign_offs: set[str] = field(default_factory=set)
    red_team_done: bool = False
    runbook: str = ""  # a link to the agent's runbook (Chapter 20)


# [start:publish-check]
def publish_check(record: AgentRecord, evidence: Evidence) -> list[str]:
    """Everything still missing before this agent may go live; an empty list means ready."""
    need = REQUIREMENTS[record.risk]
    missing = []
    if evidence.eval_cases < need.min_cases:
        missing.append(f"evaluation set has {evidence.eval_cases} cases; needs {need.min_cases}")
    if evidence.eval_pass_rate < need.min_pass_rate:
        missing.append(f"pass rate {evidence.eval_pass_rate:.0%}; needs {need.min_pass_rate:.0%}")
    for who in sorted(need.sign_offs - evidence.sign_offs):
        missing.append(f"sign-off missing: {who}")
    if need.red_team and not evidence.red_team_done:
        missing.append("red-team cases not run")
    if need.runbook and not evidence.runbook:
        missing.append("no runbook")
    return missing


# [end:publish-check]

# [start:transitions]
ALLOWED = {
    "draft": {"approved", "retired"},
    "approved": {"live", "draft", "retired"},
    "live": {"paused", "draft", "retired"},  # "draft": a material change needs a new check
    "paused": {"live", "retired"},
    "retired": set(),  # retired is final: a returning agent is a new agent
}
MATERIAL = {"model", "instructions", "tools", "data", "actions", "guardrails"}


class LifecycleError(ValueError):
    """A move the lifecycle does not allow."""


def move(record: AgentRecord, status: str, evidence: Evidence | None = None) -> AgentRecord:
    """Change an agent's status in the register, if the lifecycle allows it."""
    if status not in ALLOWED[record.status]:
        raise LifecycleError(f"{record.name}: cannot go from {record.status} to {status}")
    if status == "approved":
        missing = publish_check(record, evidence or Evidence())
        if missing:
            raise LifecycleError(f"{record.name} is not ready: " + "; ".join(missing))
    updated = replace(record, status=status)
    REGISTRY[record.name] = updated
    return updated


def record_change(record: AgentRecord, kind: str) -> AgentRecord:
    """A change to a live agent: material changes send it back through the publish check."""
    if kind in MATERIAL and record.status in {"approved", "live"}:
        return move(record, "draft")
    return record


# [end:transitions]
