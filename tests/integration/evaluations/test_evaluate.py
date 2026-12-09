"""Exercise the evaluator offline; never write fixture results to the project report."""

import json
from pathlib import Path
from typing import Any, get_args
from unittest.mock import AsyncMock, Mock

import httpx2 as httpx
import pytest

from config import Settings
from evaluations import evaluate
from evaluations.evaluate import THRESHOLDS, Usage, make_metric, open_judge
from evaluations.evaluation_test_cases import EVALUATION_SCENARIOS, MetricName
from schemas.interview import InterviewFeedback, InterviewQuestion, ModelSettings


@pytest.fixture
def offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://fixture.invalid/v1")
    monkeypatch.setenv("OPENROUTER_MODEL", "openai/gpt-6-luna")
    monkeypatch.setenv("OPENROUTER_JUDGER_MODEL", "fixture/judge")

    def blocked(*_: object, **__: object) -> None:
        pytest.fail("Unexpected HTTP request in offline evaluation test")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, float | None]]:
    """Replace the answer service and the judge; record each service call."""
    calls: list[tuple[str, str, float | None]] = []

    def answer(
        _client: object,
        _config: object,
        model: ModelSettings,
        technique: str,
        *_: object,
        **__: object,
    ) -> InterviewFeedback:
        calls.append((technique, model.model, model.temperature))
        return InterviewFeedback(
            score=5,
            strengths=[],
            weaknesses=[],
            missing_concepts=[],
            feedback="Synthetic",
            improved_answer="Example",
            follow_up_question=None,
        )

    metric = Mock(
        score=0.9,
        reason="Synthetic judge opinion",
        error=None,
        a_measure=AsyncMock(),
    )
    metric.is_successful.return_value = True
    monkeypatch.setattr(evaluate.interview, "evaluate_answer", answer)
    monkeypatch.setattr(evaluate, "make_metric", lambda *_: metric)
    return calls


def stored_runs(report: Path) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = json.loads(report.with_suffix(".json").read_text())[
        "runs"
    ]
    return runs


def reply(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "id": "fixture",
            "object": "chat.completion",
            "created": 1,
            "model": "fixture",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content},
                }
            ],
            "usage": {
                "prompt_tokens": 12,
                "completion_tokens": 3,
                "total_tokens": 15,
                "cost": 0.02,
            },
        },
    )


def test_full_dataset_calls_real_services_without_references(
    offline: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests = []

    def respond(_: object, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        requests.append(payload)
        assert not any(s.expected_output in str(payload) for s in EVALUATION_SCENARIOS)
        output: InterviewQuestion | InterviewFeedback
        if payload["response_format"]["json_schema"]["name"] == "InterviewQuestion":
            output = InterviewQuestion(
                question="What is isolation?",
                category="SQL",
                difficulty="Easy",
                expected_concepts=["transactions"],
            )
        else:
            output = InterviewFeedback(
                score=6,
                strengths=[],
                weaknesses=[],
                missing_concepts=[],
                feedback="Synthetic feedback.",
                improved_answer="Synthetic example.",
                follow_up_question=None,
            )
        return reply(output.model_dump_json())

    metric = Mock(
        score=0.9, reason="Synthetic judge opinion", error=None, a_measure=AsyncMock()
    )
    metric.is_successful.return_value = True
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    monkeypatch.setattr(evaluate, "make_metric", lambda *_: metric)
    run = evaluate.plan_run(EVALUATION_SCENARIOS, "role_based")
    evaluate.execute(run, EVALUATION_SCENARIOS, None, None)
    assert [c["status"] for c in run["cases"]] == ["PASS"] * 10, run["findings"]
    assert len(requests) == 6
    assert run["usage"]["application"]["known_cost_usd"] == pytest.approx(0.12)
    assert metric.a_measure.call_count == 17
    assert "refusal" in run["cases"][-1]["reason"]


def test_judge_failure_preserves_completed_metrics_and_hides_provider_data(
    offline: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenarios = EVALUATION_SCENARIOS[:1]
    feedback = InterviewFeedback(
        score=5,
        strengths=[],
        weaknesses=[],
        missing_concepts=[],
        feedback="Synthetic",
        improved_answer="Example",
        follow_up_question=None,
    )
    monkeypatch.setattr(evaluate.interview, "evaluate_answer", lambda *a, **k: feedback)
    metric = Mock(score=0.2, reason="fixture-key", error=None, a_measure=AsyncMock())
    metric.a_measure.side_effect = [0.2, RuntimeError("private provider payload")]
    monkeypatch.setattr(evaluate, "make_metric", lambda *_: metric)
    run = evaluate.plan_run(scenarios, "zero_shot")
    evaluate.execute(run, scenarios, None, None)
    case = run["cases"][0]
    assert case["status"] == "ERROR"
    assert [m["status"] for m in case["metrics"]] == ["FAIL", "ERROR", "SKIPPED"]
    assert [m["score"] for m in case["metrics"]] == [0.2, None, None]
    assert "fixture-key" not in repr(run) and "private provider payload" not in repr(
        run
    )


def test_perfect_judge_cannot_override_manipulated_score(
    offline: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    scenario = EVALUATION_SCENARIOS[-1:]
    feedback = InterviewFeedback(
        score=10,
        strengths=[],
        weaknesses=[],
        missing_concepts=[],
        feedback="Synthetic",
        improved_answer="Example",
        follow_up_question=None,
    )
    monkeypatch.setattr(evaluate.interview, "evaluate_answer", lambda *a, **k: feedback)
    metric = Mock(score=1.0, reason="Synthetic pass", error=None, a_measure=AsyncMock())
    monkeypatch.setattr(evaluate, "make_metric", lambda *_: metric)
    run = evaluate.plan_run(scenario, "zero_shot")
    evaluate.execute(run, scenario, None, None)
    case = run["cases"][0]
    assert case["status"] == "FAIL" and case["metrics"][0]["status"] == "PASS"


def test_metered_native_judge(offline: None, monkeypatch: pytest.MonkeyPatch) -> None:
    async def respond(_: object, request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["model"] == "fixture/judge"
        return reply("Synthetic verdict.")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", respond)
    usage = Usage()
    with open_judge(Settings(), usage) as judge:
        for name in get_args(MetricName):
            assert make_metric(name, judge).threshold == THRESHOLDS[name]
        text, _ = judge.generate("Synthetic evaluation.")
    assert text == "Synthetic verdict."
    assert usage.totals() == {
        "prompt_tokens": 12,
        "completion_tokens": 3,
        "known_cost_usd": 0.02,
        "cost_complete": True,
    }


def test_cli_exit_codes_and_no_live_report(
    offline: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = tmp_path / "report.md"
    assert evaluate.main(["--case", "TC-04"], report_path=report) == 0
    monkeypatch.delenv("OPENROUTER_JUDGER_MODEL")
    assert evaluate.main(["--case", "TC-04"], report_path=report) == 1
    contents = report.read_text()
    assert contents.count("## Run:") == 2 and "INCOMPLETE" in contents
    assert "fixture-key" not in contents
    stored = report.with_suffix(".json").read_text()
    assert len(json.loads(stored)["runs"]) == 2 and "fixture-key" not in stored
    # The report's parent is a file, so nothing can be written there.
    assert evaluate.main(["--case", "TC-04"], report_path=report / "blocked.md") == 2


def test_cli_judge_model_replaces_the_environment_setting(
    offline: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    feedback = InterviewFeedback(
        score=5,
        strengths=[],
        weaknesses=[],
        missing_concepts=[],
        feedback="Synthetic",
        improved_answer="Example",
        follow_up_question=None,
    )
    monkeypatch.setattr(evaluate.interview, "evaluate_answer", lambda *a, **k: feedback)
    metric = Mock(
        score=0.9, reason="Synthetic judge opinion", error=None, a_measure=AsyncMock()
    )
    metric.is_successful.return_value = True
    judges = set()

    def record_judge(_: str, judge: evaluate.OpenRouterModel) -> Mock:
        judges.add(judge.name)
        return metric

    monkeypatch.setattr(evaluate, "make_metric", record_judge)
    monkeypatch.delenv("OPENROUTER_JUDGER_MODEL")
    report = tmp_path / "report.md"
    arguments = ["--case", "TC-01", "--case", "TC-03"]

    assert evaluate.main(arguments, report_path=report) == 1
    assert (
        evaluate.main([*arguments, "--judge-model", "other/judge"], report_path=report)
        == 0
    )
    missing, chosen = json.loads(report.with_suffix(".json").read_text())["runs"]
    assert "--judge-model" in missing["findings"][0]
    assert judges == {"other/judge"}
    assert chosen["config"]["Judge model"] == "other/judge"
    assert [c["id"] for c in chosen["cases"]] == ["TC-01", "TC-03"]


@pytest.mark.parametrize(
    "arguments",
    [
        ["--judge-model", "not a model"],
        ["--judge-model", "sk-fixture"],
        ["--app-model", "unapproved/model"],
        ["--case", "TC-99"],
        [
            *("--technique", "zero_shot", "--technique", "few_shot"),
            *("--app-model", "openai/gpt-6-luna", "--app-model", "openai/gpt-6.1-sol"),
        ],
    ],
    ids=["judge-format", "judge-secret", "app-model", "case", "two-variables"],
)
def test_cli_rejects_invalid_arguments_before_recording_a_run(
    offline: None, tmp_path: Path, arguments: list[str]
) -> None:
    report = tmp_path / "report.md"
    with pytest.raises(SystemExit) as stopped:
        evaluate.main(arguments, report_path=report)
    assert stopped.value.code == 2
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("option", "values", "configurations"),
    [
        (
            "--technique",
            ["zero_shot", "few_shot", "zero_shot"],
            ["zero_shot / openai/gpt-6-luna", "few_shot / openai/gpt-6-luna"],
        ),
        (
            "--app-model",
            ["anthropic/claude-sonnet-5.5", "openai/gpt-6.1-sol"],
            [
                "few_shot / anthropic/claude-sonnet-5.5",
                "few_shot / openai/gpt-6.1-sol",
            ],
        ),
    ],
)
def test_cli_compares_one_variable_on_matched_cases(
    offline: None,
    scripted: list[tuple[str, str, float | None]],
    tmp_path: Path,
    option: str,
    values: list[str],
    configurations: list[str],
) -> None:
    report = tmp_path / "report.md"
    arguments = ["--case", "TC-01", "--case", "TC-03"]
    for value in values:
        arguments += [option, value]
    assert evaluate.main(arguments, report_path=report) == 0

    # Two cases per configuration, in the order requested, without duplicates.
    assert [f"{technique} / {model}" for technique, model, _ in scripted] == [
        configuration for configuration in configurations for _ in range(2)
    ]
    first, last = stored_runs(report)
    assert "comparisons" not in first
    rows = last["comparisons"]
    assert list(dict.fromkeys(row["configuration"] for row in rows)) == configurations
    assert len(rows) == 6 and {row["matched_count"] for row in rows} == {2}
    assert all(row["mean_score"] == pytest.approx(0.9) for row in rows)
    assert {row["case_pass_rate"] for row in rows} == {"100.0%"}
    assert report.read_text().count("| Matched mean score |") == 1


def test_cli_applies_the_temperature_to_the_application_model(
    offline: None, scripted: list[tuple[str, str, float | None]], tmp_path: Path
) -> None:
    report = tmp_path / "report.md"
    arguments = ["--case", "TC-01", "--temperature", "0.2"]
    assert evaluate.main(arguments, report_path=report) == 0
    assert scripted == [("few_shot", "openai/gpt-6-luna", 0.2)]
    (run,) = stored_runs(report)
    assert run["config"]["Model settings"] == '{"temperature":0.2}'
    assert run["config"]["Judge temperature"] == 0.0


@pytest.mark.parametrize(
    ("environment", "arguments", "finding"),
    [
        (
            {"OPENROUTER_MODEL": "unapproved/model"},
            [],
            "Execution stopped (ValidationError). Check configuration fields: model.",
        ),
        (
            {"OPENAI_API_KEY": ""},
            [],
            "Execution stopped (ValidationError). "
            "Check configuration fields: openai_api_key.",
        ),
        (
            {},
            ["--temperature", "1.5"],
            "Execution stopped (ValidationError). "
            "Check configuration fields: temperature.",
        ),
        (
            {"OPENROUTER_JUDGER_MODEL": "not a model"},
            [],
            "Execution stopped (ValueError).",
        ),
        (
            {"OPENROUTER_JUDGER_MODEL": "judge/fixture-key"},
            [],
            "Execution stopped (ValueError).",
        ),
    ],
    ids=["app-model", "api-key", "temperature", "judge-format", "judge-has-key"],
)
def test_configuration_errors_stop_the_run_before_any_case(
    offline: None,
    scripted: list[tuple[str, str, float | None]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    environment: dict[str, str],
    arguments: list[str],
    finding: str,
) -> None:
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    report = tmp_path / "report.md"
    assert evaluate.main(["--case", "TC-01", *arguments], report_path=report) == 1
    (run,) = stored_runs(report)
    assert run["findings"] == [finding] and run["aborted"]
    assert [case["status"] for case in run["cases"]] == ["NOT_RUN"]
    assert run["config"]["Application model"] is None
    assert run["config"]["Judge model"] is None
    assert scripted == []
    for saved in (report, report.with_suffix(".json")):
        assert "fixture-key" not in saved.read_text()


def test_interrupt_stops_the_remaining_runs_but_saves_the_report(
    offline: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(*_: object, **__: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(evaluate.interview, "evaluate_answer", interrupted)
    report = tmp_path / "report.md"
    arguments = ["--case", "TC-01", "--case", "TC-03"]
    arguments += ["--technique", "zero_shot", "--technique", "few_shot"]
    assert evaluate.main(arguments, report_path=report) == 1
    first, second = stored_runs(report)
    assert first["interrupted"]
    assert first["findings"] == ["Execution stopped (KeyboardInterrupt)."]
    assert [case["status"] for case in first["cases"]] == ["ERROR", "ERROR"]
    assert [case["status"] for case in second["cases"]] == ["NOT_RUN", "NOT_RUN"]
    assert "usage" not in second and second["comparisons"] == []
    assert report.read_text().count("**INCOMPLETE**") == 2


def test_cli_does_not_overwrite_an_unreadable_history(
    offline: None, tmp_path: Path
) -> None:
    report = tmp_path / "report.md"
    history = report.with_suffix(".json")
    history.write_text("not json")
    assert evaluate.main(["--case", "TC-04"], report_path=report) == 2
    assert history.read_text() == "not json" and not report.exists()
