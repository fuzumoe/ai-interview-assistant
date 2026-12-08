from collections.abc import Callable
from math import isfinite
from typing import Any, cast, overload

from openai import (
    APIConnectionError,
    APIError,
    APIResponseValidationError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)
from openai.types.chat import ChatCompletion, ChatCompletionMessageParam
from pydantic import BaseModel, ValidationError

from config import Settings
from schemas.interview import ApprovedModel, Effort, ModelSettings

type UsageCallback = Callable[[int | None, int | None, float | None], None]


class ServiceError(Exception):
    """Safe to display; never include provider bodies or validation input."""


class ModelRefusalError(Exception):
    """Safe to display; indicates that the model refused to process the request."""

    def __init__(self) -> None:
        super().__init__("The model declined this request. Please rephrase it.")


def create_client(settings: Settings) -> OpenAI:
    """Create an OpenAI client configured for OpenRouter.

    Args:
        settings: The application settings containing API keys and base URL.

    Returns:
        An OpenAI client instance.
    """
    return OpenAI(
        api_key=settings.openai_api_key.get_secret_value(),
        base_url=settings.openrouter_base_url,
        timeout=30.0,
        max_retries=0,
    )


def _tokens(value: object) -> int | None:
    """Validate and return the token count if it is a non-negative integer.

    Args:
        value: The value to check.

    Returns:
        The value if it is a non-negative integer, otherwise None.
    """
    return value if type(value) is int and value >= 0 else None


def _check_overrides(client: OpenAI, settings: ModelSettings) -> None:
    """Check if the requested model parameters are supported by the OpenRouter model.

    Args:
        client: The OpenAI client instance.
        settings: The model settings containing requested parameters.

    Raises:
        ServiceError: If the model does not support the requested parameters or is not listed.
    """
    requested = set(settings.model_dump(exclude={"model"}, exclude_none=True))
    if not requested:
        return
    if "reasoning_effort" in requested:
        requested.remove("reasoning_effort")
        requested.add("reasoning")
    for model in client.models.list():
        if model.id == settings.model:
            supported = (model.model_extra or {}).get("supported_parameters")
            if not isinstance(supported, list) or not requested.issubset(supported):
                raise ServiceError(
                    "The model does not advertise support for the requested parameters."
                )
            return
    raise ServiceError("The configured model is not listed by OpenRouter.")


@overload
def call_llm[T: BaseModel](
    client: OpenAI,
    messages: list[dict[str, str]],
    model: ApprovedModel,
    temperature: float | None = ...,
    max_tokens: int | None = ...,
    top_p: float | None = ...,
    *,
    output_schema: type[T],
    reasoning_effort: Effort | None = ...,
    usage: UsageCallback | None = ...,
) -> T: ...


@overload
def call_llm(
    client: OpenAI,
    messages: list[dict[str, str]],
    model: ApprovedModel,
    temperature: float | None = ...,
    max_tokens: int | None = ...,
    top_p: float | None = ...,
    *,
    output_schema: None = ...,
    reasoning_effort: Effort | None = ...,
    usage: UsageCallback | None = ...,
) -> str: ...


def call_llm(
    client: OpenAI,
    messages: list[dict[str, str]],
    model: ApprovedModel,
    temperature: float | None = None,
    max_tokens: int | None = None,
    top_p: float | None = None,
    *,
    output_schema: type[BaseModel] | None = None,
    reasoning_effort: Effort | None = None,
    usage: UsageCallback | None = None,
) -> str | BaseModel:
    """Submit one application request; do not retry or silently change parameters."""
    settings = ModelSettings(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        top_p=top_p,
        reasoning_effort=reasoning_effort,
    )
    parameters: dict[str, Any] = settings.model_dump(
        exclude={"max_tokens", "reasoning_effort"}, exclude_none=True
    )
    extra: dict[str, Any] = {"provider": {"require_parameters": True}}
    if max_tokens is not None:
        parameters["max_completion_tokens"] = max_tokens
    if reasoning_effort is not None:
        extra["reasoning"] = {"effort": reasoning_effort}
    if output_schema is not None:
        parameters["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": output_schema.__name__,
                "strict": True,
                "schema": output_schema.model_json_schema(),
            },
        }

    prompt_tokens = completion_tokens = None
    cost = None
    attempted = False
    try:
        _check_overrides(client, settings)
        attempted = True
        response = client.chat.completions.create(
            messages=cast(list[ChatCompletionMessageParam], messages),
            extra_body=extra,
            **parameters,
        )
        stats = getattr(response, "usage", None)
        prompt_tokens = _tokens(getattr(stats, "prompt_tokens", None))
        completion_tokens = _tokens(getattr(stats, "completion_tokens", None))
        value = getattr(stats, "cost", None)
        if (
            isinstance(value, (float, int))
            and not isinstance(value, bool)
            and isfinite(value)
            and value >= 0
        ):
            cost = float(value)

        if not isinstance(response, ChatCompletion):
            raise ServiceError(
                "The provider response did not match the required format."
            )
        if not response.choices:
            raise ServiceError("The provider returned no response choices.")
        choice = response.choices[0]
        if choice is None or choice.message is None:
            raise ServiceError("The provider returned no response message.")
        if choice.finish_reason == "content_filter" or choice.message.refusal:
            raise ModelRefusalError()
        content = choice.message.content
        if choice.finish_reason != "stop":
            raise ServiceError("The model response was incomplete.")
        if not content or not content.strip():
            raise ServiceError("The model returned an empty response.")
        return output_schema.model_validate_json(content) if output_schema else content
    except (AuthenticationError, PermissionDeniedError):
        raise ServiceError(
            "OpenRouter denied access. Check the server configuration."
        ) from None
    except RateLimitError:
        raise ServiceError("OpenRouter rate limit reached. Retry later.") from None
    except APITimeoutError:
        raise ServiceError("The OpenRouter request timed out.") from None
    except APIConnectionError:
        raise ServiceError("Could not connect to OpenRouter.") from None
    except (BadRequestError, NotFoundError, UnprocessableEntityError):
        raise ServiceError(
            "OpenRouter rejected the requested model or parameters."
        ) from None
    except (APIResponseValidationError, ValidationError):
        raise ServiceError(
            "The provider response did not match the required format."
        ) from None
    except APIError:
        raise ServiceError("OpenRouter could not complete the request.") from None
    finally:
        if attempted and usage is not None:
            usage(prompt_tokens, completion_tokens, cost)
