"""Report tests using synthetic observations only."""

import json
import socket
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest

from evaluations.report import (
    compare_runs,
    load_runs,
    render_report,
    render_results,
    save_report,
    write_markdown,
)


@pytest.fixture
def run() -> dict[str, Any]:
    def case(i: int, status: str, metric: str, score: float | None) -> dict[str, Any]:
        return {
            "id": f"fixture-{i}",
            "status": status,
            "reason": "Synthetic case",
            "metrics": [
                {
                    "name": "Accuracy",
                    "score": score,
                    "threshold": 0.8,
                    "status": metric,
                    "reason": "Synthetic measurement",
                }
            ],
        }

    return {
        "run_id": "fixture",
        "timestamp": "2000-01-01T00:00:00Z",
        "config": {
            "Prompt variant": "baseline",
            "Application model": "mock",
            "Judge model": "synthetic judge",
        },
        "cases": [
            {**case(1, "PASS", "PASS", 1.0), "app_latency_seconds": 0},
            case(2, "FAIL", "FAIL", 0.0),
            {
                **case(3, "ERROR", "ERROR", None),
                "app_latency_seconds": 2,
                "reason": "Synthetic judge failure",
            },
            {
                **case(4, "ERROR", "SKIPPED", None),
                "reason": "Synthetic application failure",
            },
            case(5, "NOT_RUN", "SKIPPED", None),
        ],
        "duration_seconds": 5.0,
        "usage": {
            "application": {
                "known_cost_usd": 0.125,
                "cost_complete": True,
                "prompt_tokens": 23,
                "completion_tokens": 5,
            }
        },
    }


def test_partial_run(run: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def offline(*args: object, **kwargs: object) -> None:
        pytest.fail("Rendering must not connect to a provider")

    monkeypatch.setattr(socket.socket, "connect", offline)
    text = render_report(run)
    for expected in (
        "**INCOMPLETE**",
        "| 5 | 4 | 2 | 1 | 1 | 2 | 1 |",
        "Case pass rate: **20.0%**",
        "| Accuracy | 0.50 | 2 | 5 | 1 | 1 | 1 | 2 | 20.0% |",
        "| fixture-3 | Accuracy | N/A | 0.80 | ERROR |",
        "Synthetic judge failure",
        "Synthetic application failure",
        "| Application | 23 | 5 | $0.125000 |",
        "Total evaluation cost: $0.125000 (known subtotal, incomplete)",
        "Mean application latency (seconds): 1.00 (n=2)",
        "Run duration (seconds): 5.00",
    ):
        assert expected in text
    run["cases"].pop()
    assert "**COMPLETED WITH ERRORS**" in render_report(run)


def test_empty_aborted_run_and_zero_cost(run: dict[str, Any]) -> None:
    run.update(cases=[], aborted=True, usage={})
    text = render_report(run)
    assert "**INCOMPLETE**" in text
    assert "Case pass rate: **N/A**" in text
    assert "N/A (n=0)" in text
    assert "Total evaluation cost: Unknown" in text
    run["usage"] = {
        k: {"known_cost_usd": 0, "cost_complete": True}
        for k in ("application", "judge")
    }
    assert "Total evaluation cost: $0.000000\n" in render_report(run)


def test_untrusted_fields_stay_plain_text(run: dict[str, Any]) -> None:
    payload = "<br>\n|[click](https://bad) `*_"
    run.update(run_id=payload, findings=[payload])
    run["config"][payload] = payload
    run["cases"][0]["metrics"][0]["reason"] = payload
    text = render_report(run)
    assert (
        text.count("&lt;br&gt; &#124;&#91;click&#93;(https&#58;//bad) &#96;&#42;&#95;")
        == 5
    )


def test_report_tables_have_valid_delimiter_rows(run: dict[str, Any]) -> None:
    text = render_report(run)
    lines = text.splitlines()
    headers = [
        index
        for index, line in enumerate(lines)
        if line.startswith("| ")
        and (index == 0 or not lines[index - 1].startswith("| "))
    ]
    assert len(headers) == 6
    for index in headers:
        width = lines[index].count("|") - 1
        assert lines[index + 1] == "| " + " | ".join(["---"] * width) + " |"


def test_matched_comparison(run: dict[str, Any]) -> None:
    other = deepcopy(run)
    other["config"]["Prompt variant"] = "variant"
    other["cases"].pop(0)
    other["cases"][0]["metrics"][0].update(score=0.25)
    rows = compare_runs([run, other])
    assert [
        (r["configuration"], r["matched_count"], r["mean_score"]) for r in rows
    ] == [("baseline / mock", 1, 0), ("variant / mock", 1, 0.25)]
    assert [r["completion_rate"] for r in rows] == ["40.0%", "25.0%"]
    assert [r["case_pass_rate"] for r in rows] == ["20.0%", "0.0%"]
    run["comparisons"] = rows
    assert "| variant / mock | Accuracy | 0.25 | 1 |" in render_report(run)
    other["config"]["Judge model"] = "different"
    assert compare_runs([run, other]) == []
    other["config"]["Judge model"] = run["config"]["Judge model"]
    other["cases"][0]["metrics"][0]["score"] = float("nan")
    assert compare_runs([run, other]) == []


def test_markdown_is_rendered_from_the_json_history(
    run: dict[str, Any], tmp_path: Path
) -> None:
    path = tmp_path / "nested" / "results.md"
    data_path = path.with_suffix(".json")
    assert (
        render_results([]) == "# Evaluation Results\n\nNo evaluation runs recorded.\n"
    )

    save_report([run], path)
    second = {**deepcopy(run), "run_id": "second"}
    save_report([second], path)
    assert json.loads(data_path.read_text()) == {"runs": [run, second]}
    assert path.read_text() == render_results([run, second])
    assert path.read_text().count("## Run:") == 2

    # The Markdown has no content of its own: it follows the JSON.
    data_path.write_text(json.dumps({"runs": [second]}))
    path.write_text("stale")
    write_markdown(path)
    assert path.read_text() == render_results([second])


def test_failed_save_keeps_existing_files(
    run: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "results.md"
    data_path = path.with_suffix(".json")
    save_report([run], path)
    saved = {p: p.read_bytes() for p in (path, data_path)}

    data_path.write_text("not json")
    with pytest.raises(ValueError):
        save_report([run], path)
    assert data_path.read_text() == "not json"
    data_path.write_bytes(saved[data_path])

    def fail(source: Path, target: Path) -> None:
        assert source.parent == target.parent == tmp_path
        raise OSError("Synthetic write failure")

    monkeypatch.setattr(Path, "replace", fail)
    with pytest.raises(OSError, match="Synthetic write failure"):
        save_report([run], path)
    assert {p: p.read_bytes() for p in (path, data_path)} == saved
    assert sorted(tmp_path.iterdir()) == sorted(saved)


@pytest.mark.parametrize("content", ["[]", '{"runs": {}}', '{"other": []}'])
def test_unrecognized_history_is_rejected(tmp_path: Path, content: str) -> None:
    path = tmp_path / "results.json"
    path.write_text(content)
    with pytest.raises(ValueError, match="Unrecognized"):
        load_runs(path)
    assert load_runs(tmp_path / "missing.json") == []


def test_comparison_needs_two_runs_with_one_known_judge_and_dataset(
    run: dict[str, Any],
) -> None:
    other = deepcopy(run)
    assert compare_runs([run, other])
    assert compare_runs([run]) == []
    other["config"]["Dataset revision"] = "different"
    assert compare_runs([run, other]) == []
    for unjudged in (run, other):
        unjudged["config"].update({"Dataset revision": "same", "Judge model": None})
    assert compare_runs([run, other]) == []
