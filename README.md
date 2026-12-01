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

The application and evaluation entry points are placeholders. Once implemented, the intended commands are:

```bash
uv run streamlit run app.py
uv run python -m evaluations.evaluate
```

To install the project's Git hooks and run the checks:

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

All hooks use the project's local `uv` environment; no hook repository is cloned. Pytest runs on every commit and can also be run separately with `uv run pytest`. Run a subset with `uv run pytest tests/unit` or `uv run pytest tests/integration`.

## Project structure

- `app.py` and `config.py`: planned application entry point and environment configuration.
- `docs/`: research and prompt engineering documentation.
- `prompts/`: interview prompt templates, construction, and defensive prompting.
- `schemas/`: interview data models.
- `services/`: planned interview, model integration, and security services.
- `evaluations/`: planned evaluation scripts and test cases.
- `tests/`: shared pytest fixtures and separate `unit/` and `integration/` directories mirroring the project packages.
- `reports/`: evaluation results placeholder.
- `pyproject.toml` and `uv.lock`: dependencies and locked versions.

## Evaluation results

Prompt comparisons, parameter experiments, and security results will be documented here once completed.
