# ai-interview-assistant

An in-progress AI-powered application for practising backend software engineering interviews. It aims to generate personalized questions, evaluate answers, and provide constructive feedback.

See [Research and Prompt Engineering](docs/RESEARCH.md) for the use case, interview workflow, prompting strategy, and references.

## Quick start

Requirements: Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

Install the project dependencies into the local `.venv`:

```bash
uv sync
```

If you do not already have a `.env` file, copy the example and replace the placeholder API key:

```bash
cp .env.example .env
```

Keep `.env` private and do not commit it. `Settings` in `config.py` loads the required non-empty `OPENAI_API_KEY` from `.env` or the environment; an environment variable takes precedence. Instantiate `Settings()` when configuration is needed and use `settings.openai_api_key.get_secret_value()` to pass the key to a client.

The Streamlit entry point is still a placeholder. The interview services can be used without Streamlit or DeepEval. Configure `OPENROUTER_MODEL` with an approved model available to your account. Questions and feedback require native structured-output support; the service will not silently change the model or retry with a different response format. Final summaries are plain text. Supply completed question/answer/feedback records as history; the service assigns the conversation roles.

Only the separate evaluation runner requires `OPENROUTER_JUDGER_MODEL`. Use `uv run python -m evaluations.evaluate --help` to inspect the options without making paid requests. To verify the interview services offline, run `uv run pytest tests/integration/services`.

To install the project's Git hooks and run the checks:

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

All hooks use the project's local `uv` environment; no hook repository is cloned. The commit hook runs Git-tracked and staged test files; it excludes untracked tests so they cannot depend on unstaged code hidden by pre-commit. Run `uv run pytest` to include untracked tests in the working tree, or run a subset with `uv run pytest tests/unit` or `uv run pytest tests/integration`.

## Project structure

- `app.py` and `config.py`: planned application entry point and environment configuration.
- `docs/`: research and prompt engineering documentation.
- `prompts/`: interview prompt templates, construction, and defensive prompting.
- `schemas/`: interview data models.
- `services/`: interview orchestration, guarded input handling, and OpenRouter requests.
- `evaluations/`: planned evaluation scripts and test cases.
- `tests/`: shared pytest fixtures and separate `unit/` and `integration/` directories mirroring the project packages.
- `reports/`: evaluation results placeholder.
- `pyproject.toml` and `uv.lock`: dependencies and locked versions.

## Evaluation results

Prompt comparisons, parameter experiments, and security results will be documented here once completed.
