import pytest

from schemas.interview import InterviewConfig, InterviewQuestion


@pytest.fixture
def interview_config() -> InterviewConfig:
    return InterviewConfig(
        job_title="Backend Engineer",
        seniority="Senior",
        skills=["Python", "SQL"],
        interview_focus="API design",
        difficulty="Hard",
    )


@pytest.fixture
def interview_question() -> InterviewQuestion:
    return InterviewQuestion(
        question="How would you design an idempotent API?",
        category="API design",
        difficulty="Hard",
        expected_concepts=["idempotency", "retries"],
    )
