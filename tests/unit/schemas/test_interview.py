import pytest
from pydantic import ValidationError

from schemas.interview import InterviewConfig, InterviewFeedback, InterviewQuestion


def test_interview_config_applies_defaults_and_strips_text() -> None:
    config = InterviewConfig(
        job_title="  Backend Engineer  ",
        seniority="Senior",
        skills=[" Python ", "SQL"],
        interview_type=" API design ",
        difficulty="Hard",
    )

    assert config.job_title == "Backend Engineer"
    assert config.skills == ["Python", "SQL"]
    assert config.interview_focus == "API design"
    assert config.persona == "Professional"
    assert config.question_count == 5
    assert config.job_description is None


def test_interview_config_supports_canonical_ui_fields() -> None:
    config = InterviewConfig(
        job_title="Backend Engineer",
        seniority="Mid-Level",
        skills=["Python", "SQL"],
        interview_type="System Design",
        difficulty="Hard",
        response_length="Concise",
    )

    assert config.interview_type == "System Design"
    assert config.response_length == "Concise"
    assert "interview_focus" not in config.model_dump()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("job_title", ""),
        ("job_title", "x" * 151),
        ("skills", []),
        ("seniority", "Expert"),
        ("difficulty", "Extreme"),
        ("persona", "Casual"),
        ("question_count", 0),
        ("question_count", 21),
        ("job_description", "x" * 12001),
        ("unexpected", "value"),
    ],
)
def test_interview_config_rejects_invalid_values(
    interview_config: InterviewConfig,
    field: str,
    value: object,
) -> None:
    payload = interview_config.model_dump()
    payload[field] = value

    with pytest.raises(ValidationError):
        InterviewConfig.model_validate(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("question", ""),
        ("category", ""),
        ("difficulty", "Extreme"),
        ("unexpected", "value"),
    ],
)
def test_interview_question_rejects_invalid_values(
    interview_question: InterviewQuestion,
    field: str,
    value: object,
) -> None:
    payload = interview_question.model_dump()
    payload[field] = value

    with pytest.raises(ValidationError):
        InterviewQuestion.model_validate(payload)


def test_interview_feedback_accepts_score_boundaries_and_nullable_follow_up() -> None:
    for score in (0, 10):
        feedback = InterviewFeedback(
            score=score,
            strengths=["Accurate explanation"],
            weaknesses=[],
            missing_concepts=[],
            feedback="Clear and correct.",
            improved_answer="The original answer is already complete.",
            follow_up_question=None,
        )

        assert feedback.score == score
        assert feedback.follow_up_question is None


@pytest.mark.parametrize("score", [-1, 11, 8.5, "8"])
def test_interview_feedback_rejects_out_of_range_or_non_integer_scores(
    score: object,
) -> None:
    payload: dict[str, object] = {
        "score": score,
        "strengths": [],
        "weaknesses": [],
        "missing_concepts": [],
        "feedback": "Feedback.",
        "improved_answer": "Improved answer.",
        "follow_up_question": None,
    }

    with pytest.raises(ValidationError):
        InterviewFeedback.model_validate(payload)


def test_interview_feedback_requires_follow_up_field_even_when_nullable() -> None:
    payload: dict[str, object] = {
        "score": 8,
        "strengths": [],
        "weaknesses": [],
        "missing_concepts": [],
        "feedback": "Feedback.",
        "improved_answer": "Improved answer.",
    }

    with pytest.raises(ValidationError, match="follow_up_question"):
        InterviewFeedback.model_validate(payload)
