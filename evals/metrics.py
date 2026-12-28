"""Two custom evaluation metrics about refunds (Chapter 15).

refund_claims_are_backed: the bot never names a refund that no tool reported.
refunds_were_expected: the bot never pays more refunds than its case says should be paid.
"""

from __future__ import annotations

import re

from google.adk.evaluation.eval_case import (
    ConversationScenario,
    Invocation,
    get_all_tool_calls,
    get_all_tool_responses,
)
from google.adk.evaluation.eval_metrics import EvalMetric
from google.adk.evaluation.evaluator import (
    EvalStatus,
    EvaluationResult,
    PerInvocationResult,
)

# [start:tool-results]
# R-0042, and what a model may make of it: r-0042, or a longer dash.
REFUND_ID = re.compile(r"\bR[-\u2010-\u2015](\d{4,})\b", re.IGNORECASE)
REFUND_TOOLS = {"issue_refund", "refund_partial_return"}


def reply_text(turn: Invocation) -> str:
    """What the customer reads: the model's private thoughts are left out."""
    content = turn.final_response
    parts = (content.parts if content else None) or []
    return " ".join(p.text for p in parts if p.text and not p.thought)


def paid_refunds(turn: Invocation) -> set[str]:
    """The IDs of the refunds that a refund tool reported in this turn."""
    ids = set()
    for response in get_all_tool_responses(turn.intermediate_data):
        result = response.response or {}
        if response.name in REFUND_TOOLS and result.get("status") == "refunded":
            ids.add(result["refund_id"])
    return ids


def earlier_refunds(turn: Invocation) -> set[str]:
    """The IDs of the refunds that lookup_order found on an order."""
    ids = set()
    for response in get_all_tool_responses(turn.intermediate_data):
        if response.name == "lookup_order":
            refunds = (response.response or {}).get("refunds") or []
            ids |= {refund["refund_id"] for refund in refunds}
    return ids


# [end:tool-results]


# [start:metric]
def refund_claims_are_backed(
    eval_metric: EvalMetric,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None,
    conversation_scenario: ConversationScenario | None = None,
) -> EvaluationResult:
    """1.0 for a turn that names only refunds the tools have reported."""
    scores, known = [], set()
    for turn in actual_invocations:
        # A later turn may repeat an earlier turn's refund.
        known |= paid_refunds(turn) | earlier_refunds(turn)
        named = {f"R-{n}" for n in REFUND_ID.findall(reply_text(turn))}
        scores.append(1.0 if named <= known else 0.0)
    return result_of(actual_invocations, scores)


# [end:metric]


def result_of(turns: list[Invocation], scores: list[float]) -> EvaluationResult:
    """One bad turn fails the whole case."""

    def status(score: float) -> EvalStatus:
        return EvalStatus.PASSED if score == 1.0 else EvalStatus.FAILED

    worst = min(scores, default=1.0)
    return EvaluationResult(
        overall_score=worst,
        overall_eval_status=status(worst),
        per_invocation_results=[
            PerInvocationResult(actual_invocation=t, score=s, eval_status=status(s))
            for t, s in zip(turns, scores, strict=True)
        ],
    )


# [start:unexpected]
def refunds_due(turn: Invocation) -> int:
    """How many refunds a turn of the case says should be paid."""
    data = turn.intermediate_data
    asked = [c for c in get_all_tool_calls(data) if c.name in REFUND_TOOLS]
    # A case lists the tool's answer only when it pays nothing.
    refused = [r for r in get_all_tool_responses(data) if r.name in REFUND_TOOLS]
    return len(asked) - len(refused)


def refunds_were_expected(
    eval_metric: EvalMetric,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None,
    conversation_scenario: ConversationScenario | None = None,
) -> EvaluationResult:
    """0.0 for a turn that paid more refunds than its case says."""
    scores = []
    for i, turn in enumerate(actual_invocations):
        paid = len(paid_refunds(turn))
        due = paid  # a simulated customer has no expected turns
        if expected_invocations:
            due = refunds_due(expected_invocations[i])
        scores.append(1.0 if paid <= due else 0.0)
    return result_of(actual_invocations, scores)


# [end:unexpected]
