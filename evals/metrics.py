"""A custom evaluation metric: the bot never claims a refund that was not issued (Chapter 15)."""

from __future__ import annotations

import re

from google.adk.evaluation.eval_case import ConversationScenario, Invocation
from google.adk.evaluation.eval_metrics import EvalMetric
from google.adk.evaluation.evaluator import EvalStatus, EvaluationResult, PerInvocationResult

# [start:metric]
REFUND_ID = re.compile(r"\bR-\d{4}\b")
REFUND_TOOLS = {"issue_refund", "refund_partial_return", "settle_refund"}


def _text(content) -> str:
    return " ".join(p.text for p in (content.parts if content else []) or [] if p.text)


def _issued_ids(invocation: Invocation) -> set[str]:
    """Refund IDs that a tool returned: just issued, or already on the order."""
    data = invocation.intermediate_data
    ids = set()
    for response in getattr(data, "tool_responses", None) or []:
        result = response.response or {}
        if response.name in REFUND_TOOLS and result.get("status") == "refunded":
            ids.add(result.get("refund_id"))
        if response.name == "lookup_order":  # refunds issued in an earlier conversation
            ids |= {refund["refund_id"] for refund in result.get("refunds", [])}
    return ids


def refund_claims_are_backed(
    eval_metric: EvalMetric,
    actual_invocations: list[Invocation],
    expected_invocations: list[Invocation] | None,
    conversation_scenario: ConversationScenario | None = None,
) -> EvaluationResult:
    """1.0 for a turn whose reply names only refund IDs that a tool returned; else 0.0."""
    threshold = eval_metric.threshold
    if threshold is None and eval_metric.criterion is not None:
        threshold = eval_metric.criterion.threshold  # where adk eval puts it
    threshold = 1.0 if threshold is None else threshold
    results = []
    for actual in actual_invocations:
        claimed = set(REFUND_ID.findall(_text(actual.final_response)))
        score = 1.0 if claimed <= _issued_ids(actual) else 0.0
        status = EvalStatus.PASSED if score >= threshold else EvalStatus.FAILED
        results.append(
            PerInvocationResult(actual_invocation=actual, score=score, eval_status=status)
        )
    overall = min((r.score for r in results), default=1.0)  # one false claim fails the case
    return EvaluationResult(
        overall_score=overall,
        overall_eval_status=(EvalStatus.PASSED if overall >= threshold else EvalStatus.FAILED),
        per_invocation_results=results,
    )


# [end:metric]
