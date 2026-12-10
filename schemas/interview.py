from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

"""Shared types for interview schemas."""
Seniority = Literal[
    "Junior",
    "Mid-Level",
    "Senior",
    "Lead",
    "Principal",
]
"""Seniority levels for interview configuration."""
Difficulty = Literal[
    "Easy",
    "Medium",
    "Hard",
]
"""Difficulty levels for interview questions."""

Personality = Literal[
    "Friendly",
    "Neutral",
    "Professional",
    "Strict",
]
"""Personality types for interview scenarios."""
NonEmptyText = Annotated[str, Field(min_length=1)]

type ApprovedModel = Literal[
    "openai/gpt-6-luna",
    "anthropic/claude-sonnet-5.5",
    "openai/gpt-6.1-sol",
    "anthropic/claude-sonnet-5.5",
    "openai/gpt-6.1-sol",
    "anthropic/claude-instant-5.5",
]
type Effort = Literal["none", "minimal", "low", "medium", "high", "xhigh"]
type InterviewType = Literal[
    "Technical",
    "Behavioural",
    "HR",
    "General",
    "System Design",
]
type ResponseLength = Literal["Concise", "Detailed"]


class ModelSettings(BaseModel):
    """Settings for the interview model, including parameters like temperature and reasoning effort.

    Attributes:
        model (ApprovedModel): The model to use for the interview.
        temperature (float | None): Sampling temperature for the model, between 0 and 1.
        max_tokens (int | None): Maximum number of tokens to generate, must be at least 1.
        top_p (float | None): Nucleus sampling parameter, between 0 and 1.
        reasoning_effort (Effort | None): The level of reasoning effort to apply, with options ranging from "none" to "xhigh".
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    model: ApprovedModel
    temperature: float | None = Field(default=None, ge=0, le=1)
    max_tokens: int | None = Field(default=None, ge=1)
    top_p: float | None = Field(default=None, gt=0, le=1)
    reasoning_effort: Effort | None = None


class InterviewConfig(BaseModel):
    """Configuration for an interview session, including job details, skills, and question settings.

    Attributes:
        job_title (str): The candidate's target job position, with a length between 1 and 150 characters.
        seniority (Seniority): The seniority level of the position.
        skills (list[NonEmptyText]): A list of technical skills to focus on, with at least one skill required.
        interview_type (NonEmptyText): The type of interview to conduct.
        difficulty (Difficulty): The difficulty level of the interview questions.
        persona (Personality): The personality type for the interview scenario, defaulting to "Professional".
        question_count (int): The number of questions to generate, between 1 and 20, defaulting to 5.
        response_length (ResponseLength): The expected length of responses, either "Concise" or "Detailed", defaulting to "Detailed".
        job_description (str | None): An optional job description, with a maximum length of 12,000 characters.

    Remarks:
        The `interview_focus` property provides a legacy name for the interview type, used in older prompt and evaluation code.
        The `reconcile_interview_type` method normalizes legacy field names to the canonical serialized field for compatibility with older data formats.

    Methods:
        interview_focus: Returns the legacy name used by older prompt and evaluation code.
        reconcile_interview_type: Normalizes the legacy field to the canonical serialized field for compatibility with older data formats.
    """

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    job_title: str = Field(
        min_length=1,
        max_length=150,
        description="The candidate's target job position.",
    )

    seniority: Seniority

    skills: list[NonEmptyText] = Field(
        min_length=1,
        description="Technical skills to focus on.",
    )

    interview_type: NonEmptyText = Field(
        description="The type of interview to conduct.",
    )

    difficulty: Difficulty

    persona: Personality = "Professional"

    question_count: int = Field(
        default=5,
        ge=1,
        le=20,
    )

    response_length: ResponseLength = "Detailed"

    job_description: str | None = Field(
        default=None,
        max_length=12000,
    )

    @property
    def interview_focus(self) -> str:
        """Return the legacy name used by older prompt and evaluation code."""
        return self.interview_type

    @model_validator(mode="before")
    @classmethod
    def reconcile_interview_type(cls, value: Any) -> Any:
        """Normalize the legacy field to the canonical serialized field."""
        if not isinstance(value, Mapping):
            return value
        payload = dict(value)
        if "interview_type" not in payload and "interview_focus" in payload:
            payload["interview_type"] = payload.pop("interview_focus")
        return payload


class InterviewQuestion(BaseModel):
    """An interview question with its category, difficulty, and expected concepts.
    Attributes:
        question (NonEmptyText): The candidate-facing interview question.
        category (NonEmptyText): The technical category of the question.
        difficulty (Difficulty): The difficulty level of the question.
        expected_concepts (list[str]): Technical concepts expected in a correct answer, used internally for
        candidate evaluation.
    """

    model_config = ConfigDict(extra="forbid")

    question: NonEmptyText = Field(
        description="The candidate-facing interview question.",
    )

    category: NonEmptyText = Field(
        description="The technical category of the question.",
    )

    difficulty: Difficulty

    expected_concepts: list[str] = Field(
        description=(
            "Technical concepts expected in a correct answer. "
            "Used internally for candidate evaluation."
        ),
    )


class InterviewFeedback(BaseModel):
    """Feedback for an interview question, including score, strengths, weaknesses, and suggested improvements.

    Attributes:
        score (int): Candidate performance score from 0 to 10.
        strengths (list[str]): Technically correct aspects of the answer.
        weaknesses (list[str]): Incorrect or incomplete aspects of the answer.
        missing_concepts (list[str]): Important technical concepts not addressed.
        feedback (NonEmptyText): Constructive feedback with score justification.
        improved_answer (NonEmptyText): An example of a technically improved answer.
        follow_up_question (str | None): A relevant follow-up question, or null when no follow-up is necessary.
    """

    model_config = ConfigDict(extra="forbid")

    score: int = Field(
        ge=0,
        le=10,
        strict=True,
        description="Candidate performance score from 0 to 10.",
    )

    strengths: list[str] = Field(
        description="Technically correct aspects of the answer.",
    )

    weaknesses: list[str] = Field(
        description="Incorrect or incomplete aspects of the answer.",
    )

    missing_concepts: list[str] = Field(
        description="Important technical concepts not addressed.",
    )

    feedback: NonEmptyText = Field(
        description="Constructive feedback with score justification.",
    )

    improved_answer: NonEmptyText = Field(
        description="An example of a technically improved answer.",
    )

    follow_up_question: str | None = Field(
        description=(
            "A relevant follow-up question, or null when no follow-up is necessary."
        ),
    )


class CompletedTurn(BaseModel):
    """A completed turn in the interview, including the question, candidate's answer, and feedback.

    Attributes:
        question (InterviewQuestion): The interview question asked.
        answer (NonEmptyText): The candidate's answer to the question.
        feedback (InterviewFeedback): Feedback on the candidate's answer.
        cost_usd (float | None): Total OpenRouter cost in USD for generating and evaluating this turn; null when unknown.
    """

    model_config = ConfigDict(extra="forbid")

    question: InterviewQuestion
    answer: NonEmptyText
    feedback: InterviewFeedback
    cost_usd: float | None = Field(
        default=None,
        description="Total OpenRouter cost in USD for generating and evaluating this turn; null when unknown.",
    )
