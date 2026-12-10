import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from html import escape
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile
from typing import Any

type Record = dict[str, Any]

REPORT_PATH = Path(__file__).resolve().parents[1] / "reports" / "results.md"


def _cell(value: object) -> str:
    """Escape and format a value for inclusion in a Markdown table cell.
    e.g. escape special characters, neutralize bare URLs, and format None as "N/A".


    Args:
        value: The value to be formatted.

    Returns:
        A string suitable for inclusion in a Markdown table cell.
    """
    if value is None:
        return "N/A"
    text = escape(" ".join(str(value).split()), quote=False)
    text = text.translate({ord(c): f"&#{ord(c)};" for c in r"|\`[]*_!~#@"})
    # Also neutralize bare URLs, list markers and thematic breaks in findings.
    return re.sub(
        r":(?=//)|(?<=www)\.|^(?:[-+=]|\d+[.)])(?=\s|$)|^-(?=--)",
        lambda m: "".join(f"&#{ord(c)};" for c in m[0]),
        text,
        flags=re.IGNORECASE,
    )


def _table(headers: list[str], rows: Iterable[Iterable[object]]) -> str:
    """Generate a Markdown table from headers and rows.

    Args:
        headers: List of column headers.
        rows: Iterable of rows, each row being an iterable of cell values.

    Returns:
        A string representing the Markdown table.
    """

    def row(values: Iterable[object]) -> str:
        """Format a row of values for a Markdown table.

        Args:
            values: Iterable of cell values for the row.

        Returns:
            A string representing the formatted Markdown table row.
        """
        return "| " + " | ".join(map(_cell, values)) + " |"

    separator = "| " + " | ".join(["---"] * len(headers)) + " |"
    return "\n".join([row(headers), separator, *map(row, rows)])


def _number(value: float | None) -> str:
    """Format a number for display in the report.

    Args:
        value: The number to format, or None if unavailable.

    Returns:
        A string representing the formatted number, or "N/A" if value is None.
    """
    return "N/A" if value is None else f"{value:.2f}"


def _rate(count: int, total: int) -> str:
    """Format a rate as a percentage for display in the report.

    Args:
        count: The numerator of the rate.
        total: The denominator of the rate.

    Returns:
        A string representing the formatted rate as a percentage, or "N/A" if total is zero.
    """
    return f"{count / total:.1%}" if total else "N/A"


def _score(metric: Record) -> float | None:
    """Extract and validate the score from a metric.

    Args:
        metric: A record containing metric information.

    Returns:
        The score as a float if valid, otherwise None.
    """
    value = metric["score"]
    if (
        metric["status"] in {"PASS", "FAIL"}
        and type(value) in (float, int)
        and 0 <= value <= 1
        and math.isfinite(value)
    ):
        return float(value)
    return None


def _latencies(run: Record) -> list[float]:
    """Extract application latencies from a run.

    Args:
        run: A record containing run information.

    Returns:
        A list of application latencies in seconds.
    """
    return [
        c["app_latency_seconds"]
        for c in run["cases"]
        if c.get("app_latency_seconds") is not None
    ]


def _cost(known: float | None, complete: bool) -> str:
    """Format the cost for display in the report.

    Args:
        known: The known cost, or None if unavailable.
        complete: Whether the cost data is complete.

    Returns:
        A string representing the formatted cost.
    """
    if known is None:
        return "Unknown (incomplete usage data)"
    return f"${known:.6f}" + ("" if complete else " (known subtotal, incomplete)")


def _total_cost(run: Record) -> str:
    """Calculate the total cost for a run.

    Args:
        run: A record containing run information.

    Returns:
        A string representing the total cost.
    """
    usage = [run.get("usage", {}).get(k, {}) for k in ("application", "judge")]
    costs = [u["known_cost_usd"] for u in usage if u.get("known_cost_usd") is not None]
    return _cost(
        sum(costs) if costs else None,
        len(costs) == 2 and all(u.get("cost_complete") for u in usage),
    )


def compare_runs(runs: list[Record]) -> list[Record]:
    """Compare measured pairs only; rates, latency and cost describe each whole run.

    Args:
        runs: A list of records containing run information.

    Returns:
        A list of records representing the comparison results.
    """
    if len(runs) < 2:
        return []
    configs = [run["config"] for run in runs]
    for key in ("Judge model", "Dataset revision"):
        if any(c.get(key) != configs[0].get(key) for c in configs):
            return []
    if not configs[0].get("Judge model"):
        return []

    observations = []
    for run in runs:
        observations.append(
            {
                (case["id"], m["name"], m["threshold"]): score
                for case in run["cases"]
                for m in case["metrics"]
                if (score := _score(m)) is not None
            }
        )
    matched = set.intersection(*(set(obs) for obs in observations))
    by_metric: dict[str, list[tuple[str, str, float]]] = defaultdict(list)
    for observation in sorted(matched):
        by_metric[observation[1]].append(observation)

    rows = []
    for run, config, scores in zip(runs, configs, observations, strict=True):
        counts = Counter(c["status"] for c in run["cases"])
        planned = len(run["cases"])
        latencies = _latencies(run)
        for metric, keys in sorted(by_metric.items()):
            rows.append(
                {
                    "configuration": f"{config['Prompt variant']} / {config['Application model']}",
                    "metric": metric,
                    "mean_score": mean(scores[k] for k in keys),
                    "matched_count": len(keys),
                    "completion_rate": _rate(counts["PASS"] + counts["FAIL"], planned),
                    "case_pass_rate": _rate(counts["PASS"], planned),
                    "case_fail_rate": _rate(counts["FAIL"], planned),
                    "error_rate": _rate(counts["ERROR"], planned),
                    "not_run_rate": _rate(counts["NOT_RUN"], planned),
                    "mean_latency": mean(latencies) if latencies else None,
                    "cost": _total_cost(run),
                }
            )
    return rows


def render_report(run: Record) -> str:
    """Render one complete or interrupted run, including all planned work.

    Args:
        run: A record containing run information.

    Returns:
        A string representing the rendered report for the run.
    """
    cases = run["cases"]
    counts = Counter(c["status"] for c in cases)
    planned = len(cases)
    attempted = planned - counts["NOT_RUN"]
    completed = counts["PASS"] + counts["FAIL"]
    status = "COMPLETED WITH ERRORS" if counts["ERROR"] else "COMPLETED"
    if counts["NOT_RUN"] or run.get("aborted"):
        status = "INCOMPLETE"

    lines = [
        f"## Run: {_cell(run['run_id'])}",
        "",
        f"- Timestamp (UTC): {_cell(run['timestamp'])}",
        f"- Run status: **{status}**",
        "",
        "### Configuration",
        "",
        _table(["Setting", "Value"], run["config"].items()),
        "",
        "### Execution summary",
        "",
        _table(
            [
                "Planned",
                "Attempted",
                "Completed",
                "Passed",
                "Failed",
                "Errors",
                "Not run",
            ],
            [
                [
                    planned,
                    attempted,
                    completed,
                    counts["PASS"],
                    counts["FAIL"],
                    counts["ERROR"],
                    counts["NOT_RUN"],
                ]
            ],
        ),
        "",
        f"- Case pass rate: **{_rate(counts['PASS'], planned)}**",
        f"- Attempted case rate: {_rate(attempted, planned)}",
        "",
        "### Case results",
        "",
        _table(
            ["Case", "Status", "Reason"],
            ([c["id"], c["status"], c.get("reason")] for c in cases),
        ),
        "",
        "### Individual metric results",
        "",
    ]
    grouped: dict[str, list[Record]] = defaultdict(list)
    metric_rows = []
    for case in cases:
        for m in case["metrics"]:
            grouped[m["name"]].append(m)
            metric_rows.append(
                [
                    case["id"],
                    m["name"],
                    _number(_score(m)),
                    _number(m["threshold"]),
                    m["status"],
                    m["reason"],
                ]
            )
    lines.append(
        _table(
            ["Case", "Metric", "Score", "Threshold", "Status", "Judge reason"],
            metric_rows,
        )
    )
    summary = []
    for name, metrics in sorted(grouped.items()):
        scores = [s for m in metrics if (s := _score(m)) is not None]
        statuses = Counter(m["status"] for m in metrics)
        summary.append(
            [
                name,
                _number(mean(scores) if scores else None),
                len(scores),
                len(metrics),
                statuses["PASS"],
                statuses["FAIL"],
                statuses["ERROR"],
                statuses["SKIPPED"],
                _rate(statuses["PASS"], len(metrics)),
            ]
        )
    usage_rows = []
    for component in ("application", "judge"):
        usage = run.get("usage", {}).get(component, {})
        usage_rows.append(
            [
                component.title(),
                usage.get("prompt_tokens"),
                usage.get("completion_tokens"),
                _cost(usage.get("known_cost_usd"), usage.get("cost_complete", False)),
            ]
        )
    latencies = _latencies(run)
    lines.extend(
        [
            "",
            "### Metric summary",
            "",
            _table(
                [
                    "Metric",
                    "Mean score",
                    "Scored",
                    "Planned",
                    "Pass",
                    "Fail",
                    "Error",
                    "Skipped",
                    "Pass rate (planned)",
                ],
                summary,
            ),
            "",
            "### Cost and performance",
            "",
            _table(
                ["Component", "Input tokens", "Output tokens", "Cost (USD)"], usage_rows
            ),
            "",
            f"- Total evaluation cost: {_total_cost(run)}",
            f"- Run duration (seconds): {_number(run.get('duration_seconds'))}",
            f"- Mean application latency (seconds): "
            f"{_number(mean(latencies) if latencies else None)} (n={len(latencies)})",
            "",
            "### Prompt and model comparisons",
            "",
        ]
    )
    if comparisons := run.get("comparisons"):
        lines.append(
            _table(
                [
                    "Configuration",
                    "Metric",
                    "Matched mean score",
                    "Matched observations",
                    "Completion rate",
                    "Case pass rate",
                    "Quality failure rate",
                    "Error rate",
                    "Not run rate",
                    "Mean latency (s)",
                    "Cost (USD)",
                ],
                (
                    [
                        r["configuration"],
                        r["metric"],
                        _number(r["mean_score"]),
                        r["matched_count"],
                        r["completion_rate"],
                        r["case_pass_rate"],
                        r.get("case_fail_rate"),
                        r.get("error_rate"),
                        r.get("not_run_rate"),
                        _number(r.get("mean_latency")),
                        r.get("cost", "Unknown"),
                    ]
                    for r in comparisons
                ),
            )
        )
    else:
        lines.append("No measured matched comparison is available for this run.")
    lines.extend(["", "### Findings and next steps", ""])
    if findings := run.get("findings"):
        lines.extend(f"- {_cell(f)}" for f in findings)
    else:
        lines.append("Pending developer review of the measured results.")
    return "\n".join(lines) + "\n"


def load_runs(path: Path) -> list[Record]:
    """Read the JSON run history; a missing file is an empty history.

    Args:
        path: The path to the JSON file containing the run history.

    Returns:
        A list of records representing the runs.
    """
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        raise ValueError("Unrecognized evaluation results file")
    runs: list[Record] = data["runs"]
    return runs


def render_results(runs: Iterable[Record]) -> str:
    """Render the whole report: a title followed by one section per run.

    Args:
        runs: An iterable of records containing run information.

    Returns:
        A string representing the rendered report for all runs.
    """
    sections = [render_report(run) for run in runs]
    return "\n".join(
        ["# Evaluation Results\n", *(sections or ["No evaluation runs recorded.\n"])]
    )


def _write(path: Path, text: str) -> None:
    """Replace a file atomically, assuming one report writer at a time.

    Args:
        path: The path to the file to be replaced.
        text: The content to write to the file.

    Returns:
        None
    """
    tmp_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(text.encode("utf-8"))
        tmp_path.replace(path)
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def write_markdown(path: Path = REPORT_PATH) -> None:
    """Rebuild the Markdown report from the JSON history stored beside it.

    Args:
        path: The path to the Markdown report file to be written.

    Returns:
        None
    """
    _write(path, render_results(load_runs(path.with_suffix(".json"))))


def save_report(runs: list[Record], path: Path = REPORT_PATH) -> None:
    """Add runs to the JSON history, then render the Markdown from that file.

    Args:
        runs: A list of records containing run information.
        path: The path to the Markdown report file to be written. Defaults to REPORT_PATH.

    Returns:
        None
    """
    data_path = path.with_suffix(".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    history = [*load_runs(data_path), *runs]
    _write(
        data_path,
        json.dumps({"runs": history}, indent=2, ensure_ascii=False, allow_nan=False)
        + "\n",
    )
    write_markdown(path)


if __name__ == "__main__":
    write_markdown()
    print(f"Evaluation report rendered to: {REPORT_PATH}")
