import json

import pytest

from prompts.builder import build_messages, build_system_prompt, build_user_prompt
from prompts.defensive import DEFENSIVE_PROMPT
from prompts.templates import COMMON_INSTRUCTIONS, INTERVIEW_TASKS, PROMPT_TEMPLATES
from schemas.interview import InterviewConfig, InterviewQuestion


def prompt_data(prompt: str) -> dict:
    _, opening, remainder = prompt.partition("<interview_data>\n")
    data, closing, _ = remainder.rpartition("\n</interview_data>")
    assert opening and closing
    result: dict = json.loads(data)
    return result


@pytest.mark.parametrize(
    ("technique", "task", "message"),
    [
        ("invalid", "generate_question", "Unsupported prompting technique"),
        ("zero_shot", "invalid", "Unsupported interview task"),
    ],
)
def test_system_prompt_rejects_unknown_inputs(
    technique: str, task: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        build_system_prompt(technique, task)


@pytest.mark.parametrize("technique", PROMPT_TEMPLATES)
@pytest.mark.parametrize("task", INTERVIEW_TASKS)
def test_system_prompt_includes_task_common_and_defensive_instructions(
    technique: str, task: str
) -> None:
    prompt = build_system_prompt(technique, task)

    assert INTERVIEW_TASKS[task].strip() in prompt
    assert COMMON_INSTRUCTIONS.strip() in prompt
    assert DEFENSIVE_PROMPT.strip() in prompt


def test_user_prompt_rejects_unknown_task(interview_config: InterviewConfig) -> None:
    with pytest.raises(ValueError, match="Unsupported interview task"):
        build_user_prompt(interview_config, "invalid")


@pytest.mark.parametrize(
    ("include_question", "answer"),
    [(False, None), (False, "An answer"), (True, None)],
)
def test_evaluation_requires_question_and_answer(
    interview_config: InterviewConfig,
    interview_question: InterviewQuestion,
    include_question: bool,
    answer: str | None,
) -> None:
    question = interview_question if include_question else None
    with pytest.raises(ValueError, match="Question and answer are required"):
        build_user_prompt(interview_config, "evaluate_answer", question, answer)


@pytest.mark.parametrize("history", [None, []])
def test_summary_requires_history(
    interview_config: InterviewConfig, history: list[dict] | None
) -> None:
    with pytest.raises(ValueError, match="Interview history is required"):
        build_user_prompt(interview_config, "generate_summary", history=history)


def test_question_prompt_serializes_configuration(
    interview_config: InterviewConfig,
) -> None:
    data = prompt_data(build_user_prompt(interview_config, "generate_question"))

    assert data == {
        "interview_config": interview_config.model_dump(mode="json", exclude_none=True)
    }


def test_summary_prompt_serializes_history(
    interview_config: InterviewConfig,
) -> None:
    history = [{"role": "assistant", "content": "The candidate scored 8/10."}]

    data = prompt_data(
        build_user_prompt(
            interview_config,
            "generate_summary",
            history=history,
        )
    )

    assert data == {
        "interview_config": interview_config.model_dump(
            mode="json",
            exclude_none=True,
        ),
        "conversation_history": history,
    }


def test_evaluation_prompt_preserves_answer_question_and_history(
    interview_config: InterviewConfig, interview_question: InterviewQuestion
) -> None:
    answer = 'Use an idempotency key.\nFor example: "café".'
    history = [{"role": "user", "content": "Previous answer"}]

    prompt = build_user_prompt(
        interview_config,
        "evaluate_answer",
        question=interview_question,
        answer=answer,
        history=history,
    )
    data = prompt_data(prompt)

    assert data["question"] == interview_question.model_dump(mode="json")
    assert data["candidate_answer"] == answer
    assert data["conversation_history"] == history
    assert "café" in prompt


def test_build_messages_returns_system_and_user_messages(
    interview_config: InterviewConfig, interview_question: InterviewQuestion
) -> None:
    messages = build_messages(
        technique="structured_output",
        task="evaluate_answer",
        config=interview_config,
        question=interview_question,
        answer="Use an idempotency key.",
    )

    assert [message["role"] for message in messages] == ["system", "user"]
    assert "Return a valid JSON object" in messages[0]["content"]
    user_data = prompt_data(messages[1]["content"])
    assert user_data["question"] == interview_question.model_dump(mode="json")
    assert user_data["candidate_answer"] == "Use an idempotency key."
