import json

import pytest

from prompts.builder import build_messages
from prompts.templates import INTERVIEW_TASKS, PROMPT_TEMPLATES
from schemas.interview import InterviewConfig, InterviewQuestion


@pytest.mark.parametrize(
    ("technique", "task"),
    [(technique, task) for technique in PROMPT_TEMPLATES for task in INTERVIEW_TASKS],
)
def test_prompt_pipeline_builds_complete_messages(
    technique: str,
    task: str,
    interview_config: InterviewConfig,
    interview_question: InterviewQuestion,
) -> None:
    history = [{"role": "assistant", "content": "Previous interview turn."}]
    messages = build_messages(
        technique=technique,
        task=task,
        config=interview_config,
        question=interview_question if task == "evaluate_answer" else None,
        answer="Use an idempotency key." if task == "evaluate_answer" else None,
        history=history,
    )

    assert [message["role"] for message in messages] == ["system", "user"]
    assert INTERVIEW_TASKS[task].strip() in messages[0]["content"]

    user_prompt = messages[1]["content"]
    _, opening, remainder = user_prompt.partition("<interview_data>\n")
    serialized, closing, _ = remainder.partition("\n</interview_data>")
    assert opening and closing
    payload = json.loads(serialized)

    assert payload["interview_config"] == interview_config.model_dump(
        mode="json",
        exclude_none=True,
    )
    assert payload["conversation_history"] == history
    if task == "evaluate_answer":
        assert payload["question"] == interview_question.model_dump(mode="json")
        assert payload["candidate_answer"] == "Use an idempotency key."
    else:
        assert "question" not in payload
        assert "candidate_answer" not in payload
