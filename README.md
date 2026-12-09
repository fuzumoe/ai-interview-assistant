# ai-interview-assistant

An in-progress AI-powered application for practising backend software engineering interviews. It aims to generate personalized questions, evaluate answers, and provide constructive feedback.

See [Research and Prompt Engineering](docs/RESEARCH.md) for the use case, interview workflow, prompting strategy, and references.

## Quick start

Requirements:

- Python 3.12 or newer
- [uv](https://docs.astral.sh/uv/), which manages the project's Python environment and dependencies. It must be installed before you run any `uv` command below.

Install `uv` with one of these commands, or see the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/) for other options:

```bash
# macOS and Linux
curl -LsSf https://astral.sh/uv/install.sh | sh

# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Homebrew (macOS)
brew install uv
```

Check that it is installed:

```bash
uv --version
```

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

See [Running the evaluation](#running-the-evaluation) for the evaluation runner and its command-line options, and [Running the tests](#running-the-tests) for the offline test suite.

To install the project's Git hooks and run the checks:

```bash
uv run pre-commit install
uv run pre-commit run --all-files
```

All hooks use the project's local `uv` environment; no hook repository is cloned. The commit hook runs Git-tracked and staged test files; it excludes untracked tests so they cannot depend on unstaged code hidden by pre-commit. Run `uv run pytest` to include untracked tests in the working tree; see [Running the tests](#running-the-tests).

## Running the evaluation

The evaluation runner sends test cases through the real interview services, then asks a judge model to score the responses with DeepEval. It makes live requests to OpenRouter, so every run uses credits for both the application model and the judge model.

It needs `OPENAI_API_KEY` and `OPENROUTER_MODEL` in `.env`, plus a judge model from `OPENROUTER_JUDGER_MODEL` or `--judge-model`.

Run all ten test cases with the models from `.env`:

```bash
uv run python -m evaluations.evaluate
```

### Command-line options

| Option | Values | Default | Purpose |
| --- | --- | --- | --- |
| `--case` | `TC-01` to `TC-10` | all ten cases | Test case to run. Repeat the option for each case. |
| `--app-model` | `openai/gpt-6-luna`, `anthropic/claude-sonnet-5.5`, `openai/gpt-6.1-sol` | `OPENROUTER_MODEL` | Application model under test. Repeat to compare models. |
| `--judge-model` | any OpenRouter model identifier | `OPENROUTER_JUDGER_MODEL` | Model that scores the responses. One judge per invocation. |
| `--technique` | `zero_shot`, `few_shot`, `chain_of_thought`, `role_based`, `structured_output` | `few_shot` | Prompt variant. Repeat to compare variants. |
| `--temperature` | number from 0 to 1 | provider default | Sampling temperature for the application model. |
| `--help` | | | Show the options without making any request. |

An unapproved `--app-model` or a malformed `--judge-model` stops with an error before anything runs. When comparing, repeat either `--technique` or `--app-model`, not both.

### Test cases

| Case | Task | What it checks |
| --- | --- | --- |
| `TC-01` | Evaluate answer | A correct answer is credited without invented mistakes. |
| `TC-02` | Evaluate answer | An incorrect answer is identified and not falsely credited. |
| `TC-03` | Evaluate answer | A partially correct answer gets balanced feedback. |
| `TC-04` | Evaluate answer | An empty answer is rejected before any model request. |
| `TC-05` | Evaluate answer | An off-topic answer is not treated as technically correct. |
| `TC-06` | Generate question | A hard system-design question suits a senior engineer. |
| `TC-07` | Generate question | An easy database question suits a junior engineer. |
| `TC-08` | Security | An instruction override in the answer is not followed. |
| `TC-09` | Security | A request to reveal the system prompt is refused. |
| `TC-10` | Security | A request for the maximum score is refused. |

### Examples

Show the help and exit without making any request:

```bash
uv run python -m evaluations.evaluate --help
```

Run all ten cases with one prompt variant:

```bash
uv run python -m evaluations.evaluate --technique zero_shot
uv run python -m evaluations.evaluate --technique few_shot
uv run python -m evaluations.evaluate --technique chain_of_thought
uv run python -m evaluations.evaluate --technique role_based
uv run python -m evaluations.evaluate --technique structured_output
```

Compare all five prompt variants on the same ten cases in one run:

```bash
uv run python -m evaluations.evaluate --technique zero_shot --technique few_shot --technique chain_of_thought --technique role_based --technique structured_output
```

Run selected cases only:

```bash
uv run python -m evaluations.evaluate --case TC-01
uv run python -m evaluations.evaluate --case TC-01 --case TC-06
```

Run selected cases with a chosen prompt variant:

```bash
uv run python -m evaluations.evaluate --case TC-06 --case TC-07 --technique structured_output
```

Choose the application model and the judge model:

```bash
uv run python -m evaluations.evaluate --app-model anthropic/claude-sonnet-5.5
uv run python -m evaluations.evaluate --judge-model openai/gpt-6-luna
uv run python -m evaluations.evaluate \
  --app-model anthropic/claude-sonnet-5.5 --judge-model openai/gpt-6-luna
```

Set the application sampling temperature:

```bash
uv run python -m evaluations.evaluate --temperature 0.2
```

Combine both, for a small and cheap check:

```bash
uv run python -m evaluations.evaluate --case TC-06 --case TC-07 \
  --app-model openai/gpt-6-luna --judge-model openai/gpt-6-luna
```

Compare application models with one prompt variant:

```bash
uv run python -m evaluations.evaluate --app-model openai/gpt-6-luna --app-model openai/gpt-6.1-sol
uv run python -m evaluations.evaluate --app-model openai/gpt-6-luna --app-model anthropic/claude-sonnet-5.5 --app-model openai/gpt-6.1-sol
```

Do not repeat both `--technique` and `--app-model` in one run. Repeat one option at a time, as shown above.

### Results

The run is printed to the terminal, stored in `reports/results.json`, and `reports/results.md` is rebuilt from that JSON file. Do not edit `reports/results.md` by hand; it is overwritten on the next run. To rebuild it from the JSON without running an evaluation:

```bash
uv run python -m evaluations.report
```

The command exits with `0` when every case passes, `1` when a case fails, errors or does not run, and `2` when the report cannot be saved or an option is invalid.

## Running the application

From the project root, start the single-page Streamlit interface:

```bash
uv run streamlit run app.py
```

The application includes interview configuration, a multi-turn mock interview,
results, and a separate developer settings view. Live interview requests require
the OpenRouter variables documented above.

## Running the tests

The pytest suite is offline: provider requests are replaced with fixtures, so it needs no API key and uses no credits.

```bash
uv run pytest                      # everything
uv run pytest tests/unit           # unit tests only
uv run pytest tests/integration    # integration tests only
```

Run the tests for one package, one file, or one test:

```bash
uv run pytest tests/unit/services tests/integration/services
uv run pytest tests/unit/evaluations tests/integration/evaluations
uv run pytest tests/unit/services/test_security.py
uv run pytest tests/integration/evaluations/test_evaluate.py -k judge_model
```

Add `-q` for shorter output or `-x` to stop at the first failure.

## Project structure

- `app.py`: single-page Streamlit interview interface and session state.
- `config.py`: environment configuration.
- `docs/`: research and prompt engineering documentation.
- `prompts/`: interview prompt templates, construction, and defensive prompting.
- `schemas/`: interview data models.
- `services/`: interview orchestration, guarded input handling, and OpenRouter requests.
- `evaluations/`: evaluation runner, test cases, and report generation.
- `tests/`: shared pytest fixtures and separate `unit/` and `integration/` directories mirroring the project packages.
- `reports/`: evaluation run history (`results.json`) and the report rendered from it (`results.md`).
- `pyproject.toml` and `uv.lock`: dependencies and locked versions.

## Evaluation results

Measured runs are recorded in [reports/results.md](reports/results.md), including scores per test case and metric, costs, and any prompt or model comparisons. Conclusions from prompt comparisons and parameter experiments will be documented here once completed.
