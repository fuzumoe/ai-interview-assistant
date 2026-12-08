import json
from typing import Final
from unittest.mock import MagicMock

import httpx2 as httpx
import pytest
from openai import OpenAI

from schemas.interview import InterviewFeedback
from services.openrouter import ServiceError, call_llm

MODEL: Final = "openai/gpt-6-luna"
MESSAGES = [{"role": "user", "content": "Evaluate this answer."}]


def test_sdk_sends_supported_parameters_and_validates_feedback() -> None:
    requests: list[httpx.Request] = []
    feedback = InterviewFeedback(
        score=8,
        strengths=["Relevant"],
        weaknesses=[],
        missing_concepts=[],
        feedback="Explain the trade-offs.",
        improved_answer="Use a persistent key.",
        follow_up_question=None,
    )

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": MODEL,
                            "created": 1,
                            "object": "model",
                            "owned_by": "fixture",
                            "supported_parameters": [
                                "max_tokens",
                                "top_p",
                                "reasoning",
                            ],
                        }
                    ]
                },
            )
        body = json.loads(request.content)
        assert body["model"] == MODEL
        assert body["max_completion_tokens"] == 256
        assert body["top_p"] == 0.9
        assert body["reasoning"] == {"effort": "low"}
        assert body["response_format"]["json_schema"]["name"] == "InterviewFeedback"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": feedback.model_dump_json(),
                        },
                    }
                ],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "total_tokens": 15,
                    "cost": 0.025,
                },
            },
        )

    usage = MagicMock()
    with OpenAI(
        api_key="fixture",
        http_client=httpx.Client(transport=httpx.MockTransport(respond)),
    ) as client:
        result = call_llm(
            client,
            MESSAGES,
            MODEL,
            max_tokens=256,
            top_p=0.9,
            reasoning_effort="low",
            output_schema=InterviewFeedback,
            usage=usage,
        )
    assert result == feedback
    assert [request.method for request in requests] == ["GET", "POST"]
    usage.assert_called_once_with(10, 5, 0.025)


def test_timeout_is_safe_and_records_unknown_usage() -> None:
    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("sensitive provider detail", request=request)

    usage = MagicMock()
    with (
        OpenAI(
            api_key="fixture",
            max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(timeout)),
        ) as client,
        pytest.raises(ServiceError, match="timed out") as caught,
    ):
        call_llm(client, MESSAGES, MODEL, usage=usage)
    assert "sensitive provider detail" not in str(caught.value)
    usage.assert_called_once_with(None, None, None)
