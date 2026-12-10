import json
from typing import Any

from prompts.defensive import DEFENSIVE_PROMPT
from prompts.templates import (
    COMMON_INSTRUCTIONS,
    FEW_SHOT_EXAMPLES,
    INTERVIEW_TASKS,
    OUTPUT_FORMATS,
    PROMPT_TEMPLATES,
    REASONING_STEPS,
    USER_PROMPT_TEMPLATE,
)
from schemas.interview import CompletedTurn, InterviewConfig, InterviewQuestion


def build_system_prompt(
    technique: str,
    task: str,
) -> str:
    """
    Build a system prompt using the selected
    prompting technique and interview task.

    Args:
        technique (str): The prompting technique to use.
        task (str): The interview task to perform.

    Returns:
        str: The constructed system prompt.
    """

    if technique not in PROMPT_TEMPLATES:
        raise ValueError(f"Unsupported prompting technique: {technique}")

    if task not in INTERVIEW_TASKS:
        raise ValueError(f"Unsupported interview task: {task}")

    template = PROMPT_TEMPLATES[technique]

    prompt = template.format(
        task=INTERVIEW_TASKS[task],
        examples=FEW_SHOT_EXAMPLES[task],
        steps=REASONING_STEPS[task],
        output_format=OUTPUT_FORMATS[task],
    )

    return "\n\n".join(
        [
            prompt.strip(),
            COMMON_INSTRUCTIONS.strip(),
            DEFENSIVE_PROMPT.strip(),
        ]
    )


def build_user_prompt(
    config: InterviewConfig,
    task: str,
    question: InterviewQuestion | None = None,
    answer: str | None = None,
    history: list[dict[str, Any]] | None = None,
    *,
    has_conversation: bool = False,
) -> str:
    """
    Dynamically construct the user prompt from the interview configuration and current context.

    Args:
        config (InterviewConfig): The interview configuration.
        task (str): The interview task to perform.
        question (InterviewQuestion | None): The interview question (required for answer evaluation).
        answer (str | None): The candidate's answer (required for answer evaluation).
        history (list[dict[str, Any]] | None): The conversation history (required for summary generation).
        has_conversation (bool): Whether there is existing conversation history.

    Returns:
        str: The constructed user prompt.
    """

    if task not in INTERVIEW_TASKS:
        raise ValueError(f"Unsupported interview task: {task}")

    payload: dict[str, Any] = {
        "interview_config": config.model_dump(
            mode="json",
            exclude_none=True,
        )
    }

    if task == "evaluate_answer":
        if question is None or answer is None:
            raise ValueError("Question and answer are required for answer evaluation.")

        payload["question"] = question.model_dump(mode="json")

        payload["candidate_answer"] = answer

    if task == "generate_summary" and not history and not has_conversation:
        raise ValueError("Interview history is required to generate a summary.")

    if history:
        payload["conversation_history"] = history

    interview_data = json.dumps(
        payload,
        indent=2,
        ensure_ascii=False,
    )

    return USER_PROMPT_TEMPLATE.format(interview_data=interview_data).strip()


def build_messages(
    technique: str,
    task: str,
    config: InterviewConfig,
    question: InterviewQuestion | None = None,
    answer: str | None = None,
    history: list[dict] | None = None,
    *,
    completed_turns: list[CompletedTurn] | None = None,
) -> list[dict[str, str]]:
    """
    Construct the complete message list
    for the OpenRouter API.
    """

    system_prompt = build_system_prompt(
        technique=technique,
        task=task,
    )

    if history and completed_turns:
        raise ValueError("Supply only one representation of interview history.")
    conversation = []
    for turn in completed_turns or []:
        conversation.extend(
            [
                {"role": "assistant", "content": turn.question.model_dump_json()},
                {"role": "user", "content": turn.answer},
                {"role": "assistant", "content": turn.feedback.model_dump_json()},
            ]
        )

    user_prompt = build_user_prompt(
        config=config,
        task=task,
        question=question,
        answer=answer,
        history=history,
        has_conversation=bool(conversation),
    )

    return [
        {
            "role": "system",
            "content": system_prompt,
        },
        *conversation,
        {
            "role": "user",
            "content": user_prompt,
        },
    ]
