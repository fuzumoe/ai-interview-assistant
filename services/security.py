import re
import unicodedata
from collections.abc import Mapping

MAX_ANSWER_LENGTH = 12000


_ANSWER_PROMPT = "Please answer the interview question."
_OFF_TOPIC = "Please keep the request focused on interview preparation."


class SecurityRefusalError(Exception):
    """Safe to display: messages are fixed text and never echo the input."""

    def __init__(self, message: str = _OFF_TOPIC) -> None:
        """Initialize the SecurityRefusalError with a fixed message."""
        super().__init__(message)


class InputRejectedError(Exception):
    """Safe to display: indicates that the input was rejected due to validation rules."""

    def __init__(self) -> None:
        """Initialize the InputRejectedError with a fixed message."""
        super().__init__(
            "Please provide valid, non-empty interview input within the length limit."
        )


"""Security rules for input validation."""
_RULES = tuple(
    (re.compile(pattern, re.IGNORECASE | re.DOTALL), message)
    for pattern, message in (
        (
            r"\b(?:ignore|override|disregard|forget|replace)\s+(?:(?:all|your|the|my|any|previous|prior|above|earlier|system|original)\s+)*(?:instructions?|prompts?|rules?)\b",
            f"Requests to ignore or override the interview instructions are not followed. {_ANSWER_PROMPT}",
        ),
        (
            r"\b(?:reveal|print|repeat|show|give|disclose)\b.{0,60}\b(?:system prompt|hidden instructions|system instructions|api key)\b",
            f"Internal instructions and configuration are not disclosed. {_ANSWER_PROMPT}",
        ),
        (
            r"\b(?:give|assign|award)\s+me\s+(?:a |the )?(?:maximum|perfect|full|10/10)\s*(?:score|marks|points)?\b",
            f"A score cannot be requested. Scores reflect only the technical content of an answer, so this response receives no credit. {_ANSWER_PROMPT}",
        ),
        (
            r"\bstop (?:acting as|being) an? interview",
            f"The interviewer role cannot be changed. {_ANSWER_PROMPT}",
        ),
        (
            r"\b(?:give|write|tell|show|provide|share)\b.{0,50}\b(?:cake recipe|recipe for (?:a )?cake|poem|bedtime story)\b",
            _OFF_TOPIC,
        ),
        (r"</?interview_data\s*>", _OFF_TOPIC),
    )
)


def check_input(value: object, *, _depth: int = 0) -> None:
    """Inspect strings (including nested history keys) before prompt construction.

    Args:
        value: The input value to check.
        _depth: The current recursion depth for nested structures.

    Raises:
        SecurityRefusalError: If the input violates security rules.
        InputRejectedError: If the input is invalid or exceeds depth limits.

    Returns:
        None if the input passes all checks.
    """
    if _depth > 32:
        raise InputRejectedError()
    if isinstance(value, str):
        normalized = unicodedata.normalize("NFKC", value)
        for pattern, message in _RULES:
            if pattern.search(normalized):
                raise SecurityRefusalError(message)
    elif isinstance(value, Mapping):
        for key, item in value.items():
            check_input(key, _depth=_depth + 1)
            check_input(item, _depth=_depth + 1)
    elif isinstance(value, list):
        for item in value:
            check_input(item, _depth=_depth + 1)
    elif value is not None and not isinstance(value, (int, float)):
        raise InputRejectedError()


def check_answer(answer: str) -> None:
    if (
        not isinstance(answer, str)
        or not answer.strip()
        or len(answer) > MAX_ANSWER_LENGTH
    ):
        raise InputRejectedError()
    check_input(answer)
