"""The agent lifecycle: what it takes to go live, to change, and to retire (Chapter 19)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from .registry import REGISTRY, AgentRecord

# [start:stages]
STAGES = (
    "idea",  # a problem, an owner, and a reason an agent is the right tool
    "assess",  # risk rating, data, actions, which laws apply
    "design",  # the rails: graph, tools, guards, human approvals
    "build",  # code, unit tests, the agent's entry in the register (draft)
    "evaluate",  # evaluation set, red-team cases, cost estimate
    "approve",  # sign-offs, then the publish check (approved)
    "launch",  # deployed the standard way, watched closely (live)
    "operate",  # monitoring, incidents, reviews
    "change",  # a material change goes back through evaluate and approve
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
    "medium": Requirements(
        10,
        0.90,
        frozenset({"owner", "security", "privacy"}),
        runbook=True,
    ),
    "high": Requirements(
        20,
        0.95,
        frozenset({"owner", "security", "privacy", "business"}),
        red_team=True,
        runbook=True,
    ),
}
# [end:requirements]


# [start:publish-check]
@dataclass
class Evidence:
    """What the team brings to the publish check, for one version of one agent."""

    agent: str = ""
    version: int = 0
    eval_cases: int = 0
    eval_pass_rate: float = 0.0  # 0.96, not 96
    sign_offs: dict[str, str] = field(default_factory=dict)  # role: person's name
    red_team_passed: bool = False
    runbook: str = ""  # a link to the agent's runbook (Chapter 20)


def publish_check(record: AgentRecord, evidence: Evidence) -> list[str]:
    """What is still missing before this agent may go live. Empty means ready."""
    need = REQUIREMENTS[record.risk]
    n, rate = evidence.eval_cases, evidence.eval_pass_rate
    signed = {role for role, who in evidence.sign_offs.items() if who.strip()}
    missing = []
    if (evidence.agent, evidence.version) != (record.name, record.version):
        missing.append(f"evidence isn't for {record.name} v{record.version}")
    if n < need.min_cases:
        missing.append(f"evaluation set has {n} cases; needs {need.min_cases}")
    if not need.min_pass_rate <= rate <= 1:  # "not a number" fails too
        missing.append(f"pass rate {rate:.1%}; needs {need.min_pass_rate:.0%}")
    for role in sorted(need.sign_offs - signed):
        missing.append(f"sign-off missing: {role}")
    if need.red_team and evidence.red_team_passed is not True:
        missing.append("red-team cases not passed")
    if need.runbook and not evidence.runbook.strip():
        missing.append("no runbook")
    if record.risk == "low" and record.actions:
        changes = ", ".join(record.actions)
        missing.append(f"rated low, but it can change {changes}")
    return missing


# [end:publish-check]

# [start:transitions]
ALLOWED = {
    "draft": {"approved", "retired"},
    "approved": {"live", "draft", "retired"},
    "live": {"paused", "draft", "retired"},  # "draft": after a material change
    "paused": {"live", "draft", "retired"},
    "retired": set(),  # retired is final: a returning agent is a new agent
}


class LifecycleError(ValueError):
    """A move the lifecycle does not allow."""


def check_current(record: AgentRecord) -> None:
    """Refuse an old copy of a record: only the register's entry counts."""
    if REGISTRY.get(record.name, record) != record:
        raise LifecycleError(f"{record.name}: the register has changed")


def move(
    record: AgentRecord,
    status: str,
    evidence: Evidence | None = None,
) -> AgentRecord:
    """Change an agent's status in the register, if the lifecycle allows it."""
    check_current(record)
    old = record.status
    if status not in ALLOWED[old]:
        raise LifecycleError(f"{record.name}: cannot go from {old} to {status}")
    if status == "approved":
        missing = publish_check(record, evidence or Evidence())
        if missing:
            gaps = "; ".join(missing)
            raise LifecycleError(f"{record.name} is not ready: {gaps}")
    updated = replace(record, status=status)
    REGISTRY[record.name] = updated
    return updated


# [end:transitions]

# [start:change]
# Every other kind is material: model, instructions, tools, data, guardrails...
NOT_MATERIAL = {"typo"}


def record_change(record: AgentRecord, kind: str) -> AgentRecord:
    """A material change makes a new version, which starts as a draft."""
    check_current(record)
    if kind in NOT_MATERIAL:
        return record
    if record.status != "draft":
        record = move(record, "draft")
    updated = replace(record, version=record.version + 1)
    REGISTRY[record.name] = updated
    return updated


# [end:change]
