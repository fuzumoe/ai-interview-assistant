"""Development-only interview evaluations.

Run `uv run python -m evaluations.evaluate --case TC-06` for a single question,
or omit `--case` for all ten scenarios; repeat `--case` to select several.
Repeat `--technique` or `--app-model` to compare one variable at a time.
Configure OPENAI_API_KEY and OPENROUTER_MODEL on the server, and choose the
judge with OPENROUTER_JUDGER_MODEL or `--judge-model`. Live runs send the synthetic cases
to the configured provider and can incur separate generation and judging costs.

Review the reference assessments in test_cases before drawing conclusions.
The CLI prints the measured results, adds them to reports/results.json and
rebuilds reports/results.md from that file; it exits with 0 on success, 1 for
failed/incomplete runs, and 2 for a write error. Run
`uv run python -m evaluations.report` to rebuild the Markdown from the JSON alone.
Run `uv run pytest tests/unit/evaluations tests/integration/evaluations` for offline verification.
"""
