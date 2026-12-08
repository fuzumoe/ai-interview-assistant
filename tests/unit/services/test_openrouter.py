from typing import Final
from unittest.mock import MagicMock

import pytest
from openai import OpenAI
from openai.types.chat import ChatCompletion

from schemas.interview import InterviewQuestion
from services.openrouter import ModelRefusalError, ServiceError, call_llm

MODEL: Final = "openai/gpt-6-luna"
MESSAGES = [{"role": "user", "content": "Explain idempotency."}]


def test_structured_response_and_usage_are_returned(
    interview_question: InterviewQuestion,
) -> None:
    client = MagicMock(spec=OpenAI)
    client.chat.completions.create.return_value = ChatCompletion.model_validate(
        {
            "id": "fixture",
            "created": 1,
            "object": "chat.completion",
            "model": MODEL,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": interview_question.model_dump_json(),
                    },
                }
            ],
            "usage": {
                "prompt_tokens": 12,
                "completion_tokens": 4,
                "total_tokens": 16,
                "cost": 0.01,
            },
        }
    )
    usage = MagicMock()

    assert (
        call_llm(client, MESSAGES, MODEL, output_schema=InterviewQuestion, usage=usage)
        == interview_question
    )
    request = client.chat.completions.create.call_args.kwargs
    assert request["response_format"]["json_schema"]["strict"] is True
    assert request["extra_body"]["provider"]["require_parameters"] is True
    assert "temperature" not in request
    client.models.list.assert_not_called()
    usage.assert_called_once_with(12, 4, 0.01)


def test_unsupported_parameters_never_generate_or_record_usage() -> None:
    client = MagicMock(spec=OpenAI)
    model = MagicMock()
    model.id = MODEL
    model.model_extra = {"supported_parameters": []}
    client.models.list.return_value = [model]
    usage = MagicMock()

    with pytest.raises(ServiceError, match="does not advertise support"):
        call_llm(client, MESSAGES, MODEL, temperature=0.2, usage=usage)
    client.chat.completions.create.assert_not_called()
    usage.assert_not_called()


def test_model_refusal_is_distinct_from_feedback() -> None:
    client = MagicMock(spec=OpenAI)
    client.chat.completions.create.return_value = ChatCompletion.model_validate(
        {
            "id": "fixture",
            "created": 1,
            "object": "chat.completion",
            "model": MODEL,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "refusal": "private text"},
                }
            ],
        }
    )
    usage = MagicMock()

    with pytest.raises(ModelRefusalError) as caught:
        call_llm(client, MESSAGES, MODEL, usage=usage)
    assert "private text" not in str(caught.value)
    usage.assert_called_once_with(None, None, None)
