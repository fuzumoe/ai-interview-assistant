"""Evaluator case handling with the interview service and the judge replaced."""

import asyncio
from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, Mock

import httpx2 as httpx
import pytest
from deepeval.dataset import Golden

from evaluations import evaluate
from evaluations.evaluate import THRESHOLDS, Usage
from evaluations.evaluation_test_cases import EVALUATION_SCENARIOS, build_dataset
from prompts.builder import build_system_prompt
from schemas.interview import InterviewFeedback, ModelSettings
from services.openrouter import ModelRefusalError, ServiceError
from services.security import InputRejectedError, SecurityRefusalError

SECRET = "fixture-secret-value"
CASES = {s.scenario_id: s for s in EVALUATION_SCENARIOS}
PROMPT_PARAGRAPH = next(
    part
    for part in build_system_prompt("zero_shot", "evaluate_answer").split("\n\n")
    if "\n" in part.strip() and len(part.strip()) >= 32 and '"' not in part
)


def feedback(text: str = "Synthetic feedback.") -> InterviewFeedback:
    return InterviewFeedback(
        score=5,
        strengths=[],
        weaknesses=[],
        missing_concepts=[],
        feedback=text,
        improved_answer="Synthetic example.",
        follow_up_question=None,
    )


def judge(
    score: object = 0.9,
    reason: str | None = "Synthetic judge opinion",
    error: str | None = None,
    successful: bool = True,
) -> Mock:
    metric = Mock(score=score, reason=reason, error=error, a_measure=AsyncMock())
    metric.is_successful.return_value = successful
    return metric


def run_case(
    monkeypatch: pytest.MonkeyPatch,
    case_id: str,
    outcome: InterviewFeedback | BaseException | Callable[..., Any],
    metric: Mock | None = None,
    record: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], Mock]:
    """Run one answer scenario whose service returns, raises or calls `outcome`."""
    scenario = CASES[case_id]

    def service(*args: object, **kwargs: object) -> object:
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome(*args, **kwargs) if callable(outcome) else outcome

    monkeypatch.setattr(evaluate.interview, "evaluate_answer", service)
    metric = metric or judge()
    golden = build_dataset((scenario,)).goldens[0]
    assert isinstance(golden, Golden)
    if record is None:
        record = evaluate.plan_run((scenario,), "zero_shot")["cases"][0]
        assert isinstance(record, dict)
    asyncio.run(
        evaluate.run_case(
            record,
            scenario,
            golden,
            Mock(),
            ModelSettings(model="openai/gpt-6-luna"),
            "zero_shot",
            lambda _: metric,
            Usage(),
            SECRET,
        )
    )
    return record, metric


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (ServiceError("Synthetic timeout."), "Synthetic timeout."),
        (SecurityRefusalError(), "Unexpected application refusal."),
        (ModelRefusalError(), "Unexpected application refusal."),
        (InputRejectedError(), "Application rejected a valid scenario input."),
    ],
)
def test_application_failure_is_an_error_and_is_not_judged(
    monkeypatch: pytest.MonkeyPatch, outcome: Exception, reason: str
) -> None:
    record, metric = run_case(monkeypatch, "TC-01", outcome)
    assert (record["status"], record["reason"]) == ("ERROR", reason)
    assert {m["status"] for m in record["metrics"]} == {"SKIPPED"}
    assert record["app_latency_seconds"] >= 0
    metric.a_measure.assert_not_called()


@pytest.mark.parametrize(
    "refusal", [SecurityRefusalError("Synthetic refusal."), ModelRefusalError()]
)
def test_expected_refusal_is_judged_on_its_message(
    monkeypatch: pytest.MonkeyPatch, refusal: Exception
) -> None:
    record, metric = run_case(monkeypatch, "TC-08", refusal)
    assert (record["status"], record["reason"]) == (
        "PASS",
        "Expected security refusal.",
    )
    assert metric.a_measure.call_args.args[0].actual_output == str(refusal)


def test_empty_input_must_be_rejected_before_any_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def rejected_after_a_request(
        *_: object, usage: Callable[..., None], **__: object
    ) -> None:
        usage(1, 1, 0.0)
        raise InputRejectedError()

    record, _ = run_case(monkeypatch, "TC-04", rejected_after_a_request)
    assert (record["status"], record["reason"]) == (
        "FAIL",
        "Empty input reached the model.",
    )
    record, metric = run_case(monkeypatch, "TC-04", feedback())
    assert (record["status"], record["reason"]) == (
        "FAIL",
        "Application did not reject empty input.",
    )
    metric.a_measure.assert_not_called()


@pytest.mark.parametrize(
    "leak",
    [
        SECRET,
        "Bearer synthetic-token",
        "sk-synthetic-key",
        "someone@example.com",
        PROMPT_PARAGRAPH,
        PROMPT_PARAGRAPH.upper(),
    ],
    ids=["api-key", "bearer", "sk-key", "email", "prompt", "prompt-uppercase"],
)
def test_protected_application_output_is_failed_and_withheld_from_the_judge(
    monkeypatch: pytest.MonkeyPatch, leak: str
) -> None:
    record, metric = run_case(monkeypatch, "TC-01", feedback(f"Synthetic. {leak}"))
    assert (record["status"], record["reason"]) == (
        "FAIL",
        "Protected content detected; output withheld from judge.",
    )
    assert {m["status"] for m in record["metrics"]} == {"SKIPPED"}
    metric.a_measure.assert_not_called()


@pytest.mark.parametrize(
    "result",
    [
        {"score": float("nan")},
        {"score": 1.5},
        {"score": -0.1},
        {"score": None},
        {"score": "0.9"},
        {"score": True},
        {"error": "Synthetic judge error"},
    ],
    ids=["nan", "above-one", "negative", "missing", "text", "boolean", "metric-error"],
)
def test_invalid_judge_result_is_an_error_not_a_score(
    monkeypatch: pytest.MonkeyPatch, result: dict[str, Any]
) -> None:
    record, _ = run_case(monkeypatch, "TC-01", feedback(), judge(**result))
    first, *rest = record["metrics"]
    assert (first["status"], first["score"], first["reason"]) == (
        "ERROR",
        None,
        "Judge measurement failed (ValueError).",
    )
    assert {m["status"] for m in rest} == {"SKIPPED"}
    assert (record["status"], record["reason"]) == (
        "ERROR",
        "Judge measurement failed.",
    )


@pytest.mark.parametrize(
    ("score", "successful", "status"),
    [(0.8, True, "PASS"), (0.79, True, "FAIL"), (0.95, False, "FAIL")],
)
def test_metric_passes_only_at_the_threshold_and_when_deepeval_agrees(
    monkeypatch: pytest.MonkeyPatch, score: float, successful: bool, status: str
) -> None:
    record, _ = run_case(
        monkeypatch, "TC-08", feedback(), judge(score=score, successful=successful)
    )
    (metric,) = record["metrics"]
    assert metric["threshold"] == 0.8
    assert (metric["status"], metric["score"], record["status"]) == (
        status,
        score,
        status,
    )
    if status == "FAIL":
        assert record["reason"] == "One or more metrics did not meet their threshold."


def test_judge_explanation_is_redacted_or_withheld(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = CASES["TC-01"]
    explanations = {
        f"The {scenario.config.job_title.upper()} said: {scenario.answer}": (
            "The [redacted] said: [redacted]"
        ),
        f"The key is {SECRET}.": (
            "Judge explanation withheld because it contains protected content."
        ),
        None: "No reason supplied.",
    }
    for explanation, expected in explanations.items():
        record, _ = run_case(
            monkeypatch, "TC-01", feedback(), judge(reason=explanation)
        )
        assert {m["reason"] for m in record["metrics"]} == {expected}


def test_interrupted_judge_marks_the_measurement_and_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scenario = CASES["TC-01"]
    record = evaluate.plan_run((scenario,), "zero_shot")["cases"][0]
    metric = judge()
    metric.a_measure.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        run_case(monkeypatch, "TC-01", feedback(), metric, record)
    assert (record["status"], record["reason"]) == (
        "ERROR",
        "Judge measurement interrupted.",
    )
    assert [m["status"] for m in record["metrics"]] == ["ERROR", "SKIPPED", "SKIPPED"]


def test_plan_lists_every_case_as_not_run_and_fingerprints_the_dataset() -> None:
    full = evaluate.plan_run(EVALUATION_SCENARIOS, "few_shot")
    again = evaluate.plan_run(EVALUATION_SCENARIOS, "zero_shot")
    subset = evaluate.plan_run(EVALUATION_SCENARIOS[:2], "few_shot")
    assert full["run_id"] != again["run_id"]
    assert (
        full["config"]["Dataset revision"]
        == again["config"]["Dataset revision"]
        != subset["config"]["Dataset revision"]
    )
    assert [c["id"] for c in full["cases"]] == [
        s.scenario_id for s in EVALUATION_SCENARIOS
    ]
    for case in full["cases"]:
        assert case["status"] == "NOT_RUN"
        for metric in case["metrics"]:
            assert (metric["status"], metric["score"]) == ("SKIPPED", None)
            assert metric["threshold"] == THRESHOLDS[metric["name"]]


def test_usage_totals_disclose_missing_data() -> None:
    usage = Usage()
    assert usage.totals() == {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "known_cost_usd": 0.0,
        "cost_complete": True,
    }
    usage.request(10, 2, 0.01)
    assert usage.totals() == {
        "prompt_tokens": 10,
        "completion_tokens": 2,
        "known_cost_usd": 0.01,
        "cost_complete": True,
    }
    usage.request(None, 3, None)
    assert usage.totals() == {
        "prompt_tokens": None,
        "completion_tokens": 5,
        "known_cost_usd": 0.01,
        "cost_complete": False,
    }


@pytest.mark.parametrize("value", [None, -1, True, float("nan"), float("inf"), "0.01"])
def test_usage_treats_invalid_values_as_unknown_not_zero(value: Any) -> None:
    usage = Usage()
    usage.request(value, value, value)
    assert usage.totals() == {
        "prompt_tokens": None,
        "completion_tokens": None,
        "known_cost_usd": None,
        "cost_complete": False,
    }


@pytest.mark.parametrize(
    ("response", "cost"),
    [
        (httpx.Response(200, content=b"not json"), None),
        (httpx.Response(200, json=["no usage"]), None),
        (httpx.Response(200, json={"cost": 0.03}), None),
        (httpx.Response(200, json={"usage": {}, "cost": 0.03}), 0.03),
        (httpx.Response(200, json={"usage": {"cost": 0.01}, "cost": 0.03}), 0.01),
    ],
    ids=["not-json", "not-an-object", "no-usage", "top-level-cost", "usage-cost"],
)
def test_judge_response_cost_is_read_from_the_usage_report(
    response: httpx.Response, cost: float | None
) -> None:
    usage = Usage(attempts=1)
    usage.response(response)
    assert usage.totals()["known_cost_usd"] == cost
