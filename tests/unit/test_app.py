from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from streamlit.testing.v1 import AppTest

from app import _format_cost, _normalize_skills, _sum_costs
from schemas.interview import (
    CompletedTurn,
    InterviewConfig,
    InterviewFeedback,
    InterviewQuestion,
)

APP = str(Path(__file__).parents[2] / "app.py")


def test_skills_are_split_trimmed_and_deduplicated() -> None:
    skills = _normalize_skills(["Kafka", " redis,  gRPC ", "kafka", " "])

    assert skills == ["Kafka", "redis", "gRPC"]


@pytest.mark.parametrize(
    ("costs", "total"),
    [([], None), ([0.001, None], None), ([0.001, 0.002], pytest.approx(0.003))],
    ids=["no-requests", "unknown-part", "known-parts"],
)
def test_turn_cost_is_unknown_unless_every_request_reported_cost(
    costs: list[float | None], total: float | None
) -> None:
    assert _sum_costs(costs) == total


def test_cost_is_displayed_with_unknown_fallback() -> None:
    assert _format_cost(0.0012345) == "Cost: $0.001234"
    assert _format_cost(None) == "Cost unavailable"


def test_configuration_form_starts_interview_with_validated_config(
    monkeypatch: pytest.MonkeyPatch, interview_question: InterviewQuestion
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    monkeypatch.setenv("OPENROUTER_MODEL", "openai/gpt-6-luna")
    received: dict[str, Any] = {}

    def generate(
        _: object, config: InterviewConfig, *args: object, **kwargs: object
    ) -> InterviewQuestion:
        received["config"] = config
        return interview_question

    monkeypatch.setattr("services.interview.generate_question", generate)
    monkeypatch.setattr("services.openrouter.create_client", lambda _: MagicMock())

    at = AppTest.from_file(APP).run(timeout=20)
    at.text_input[0].set_value("Backend Engineer")
    at.multiselect[0].set_value(["Python", "SQL"])
    next(b for b in at.button if b.label == "Start Interview").click()
    at.run(timeout=20)

    assert not at.exception
    assert at.session_state.view == "interview"
    assert at.session_state.current_question == interview_question
    assert received["config"] == InterviewConfig(
        job_title="Backend Engineer",
        seniority="Senior",
        skills=["Python", "SQL"],
        interview_type="Technical",
        difficulty="Hard",
        persona="Neutral",
        question_count=5,
        response_length="Detailed",
    )


def test_developer_settings_apply_only_parameters_moved_off_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "mock")
    monkeypatch.setenv("OPENROUTER_MODEL", "openai/gpt-6-luna")

    at = AppTest.from_file(APP).run(timeout=20)
    at.button(key="nav-settings").click().run(timeout=20)
    at.select_slider(key="setting-temperature").set_value(0.3)
    next(b for b in at.button if b.label == "Apply Settings").click()
    at.run(timeout=20)

    assert not at.exception
    assert at.session_state.applied_settings == {
        "model": "openai/gpt-6-luna",
        "temperature": 0.3,
        "max_tokens": None,
        "top_p": None,
        "reasoning_effort": None,
    }

    # The applied value is still shown after leaving the screen and returning.
    at.button(key="nav-configuration").click().run(timeout=20)
    at.button(key="nav-settings").click().run(timeout=20)
    assert at.select_slider(key="setting-temperature").value == 0.3
    assert at.select_slider(key="setting-top-p").value == "Default"


def test_interview_view_renders_evaluated_turn_with_escaped_model_text(
    interview_config: InterviewConfig, interview_question: InterviewQuestion
) -> None:
    turn = CompletedTurn(
        question=interview_question,
        answer="Use an idempotency key.",
        feedback=InterviewFeedback(
            score=3,
            strengths=[],
            weaknesses=["Ignores <script>alert(1)</script> retries"],
            missing_concepts=["Key storage"],
            feedback="Explain where the key is stored.",
            improved_answer="Persist the key with the response.",
            follow_up_question=None,
        ),
        cost_usd=0.0123456,
    )

    at = AppTest.from_file(APP)
    at.session_state["view"] = "interview"
    at.session_state["status"] = "awaiting_answer"
    at.session_state["interview_config"] = interview_config
    at.session_state["completed_turns"] = [turn.model_dump(mode="json")]
    at.session_state["current_question"] = interview_question
    at.run(timeout=20)

    assert not at.exception
    card = next(h.value for h in at.html if "Answer Evaluation" in h.value)
    assert "Score: 3/10" in card and "score-poor" in card
    assert "None identified" in card
    assert "&lt;script&gt;" in card and "<script>" not in card
    assert "Cost: $0.012346" in [caption.value for caption in at.caption]
    assert at.chat_input


def test_results_view_computes_scores_and_survives_failed_summary(
    interview_config: InterviewConfig, interview_question: InterviewQuestion
) -> None:
    def turn(category: str, score: int) -> dict[str, Any]:
        return CompletedTurn(
            question=interview_question.model_copy(update={"category": category}),
            answer="An answer.",
            feedback=InterviewFeedback(
                score=score,
                strengths=[],
                weaknesses=["Skips <b>retries</b>"],
                missing_concepts=["Key storage"],
                feedback="Feedback.",
                improved_answer="Improved.",
                follow_up_question=None,
            ),
        ).model_dump(mode="json")

    at = AppTest.from_file(APP)
    at.session_state["view"] = "results"
    at.session_state["status"] = "complete"
    at.session_state["interview_config"] = interview_config
    at.session_state["completed_turns"] = [
        turn("APIs", 9),
        turn("APIs", 6),
        turn("Databases", 4),
    ]
    at.session_state["summary_attempted"] = True
    at.session_state["action_error"] = "The OpenRouter request timed out."
    at.run(timeout=20)

    assert not at.exception
    page = " ".join(h.value for h in at.html)
    assert "6.3<small>/10</small>" in page and "9<small>/10</small>" in page
    assert "3<small>/5</small>" in page
    assert "width: 75%" in page and "width: 40%" in page
    assert "None identified" in page
    assert page.count("Skips &lt;b&gt;retries&lt;/b&gt;") == 1 and "<b>" not in page
    assert {b.label for b in at.button} >= {"Retry Summary", "Start New Interview"}
    assert "Reset Interview" not in {b.label for b in at.button}
