from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

# Shared types
Seniority = Literal[
    "Junior",
    "Mid-Level",
    "Senior",
    "Lead",
    "Principal",
]

Difficulty = Literal[
    "Easy",
    "Medium",
    "Hard",
]

Personality = Literal[
    "Friendly",
    "Neutral",
    "Professional",
    "Strict",
]

NonEmptyText = Annotated[str, Field(min_length=1)]


class InterviewConfig(BaseModel):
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

    interview_focus: NonEmptyText

    difficulty: Difficulty

    persona: Personality = "Professional"

    question_count: int = Field(
        default=5,
        ge=1,
        le=20,
    )

    job_description: str | None = Field(
        default=None,
        max_length=12000,
    )


class InterviewQuestion(BaseModel):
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
