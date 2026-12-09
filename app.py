from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from html import escape
from statistics import mean
from typing import Any, cast, get_args

import streamlit as st
from openai import OpenAI
from pydantic import ValidationError

from config import Settings
from prompts.templates import PROMPT_TEMPLATES
from schemas.interview import (
    ApprovedModel,
    CompletedTurn,
    Effort,
    InterviewConfig,
    InterviewFeedback,
    InterviewQuestion,
    ModelSettings,
)
from services.interview import evaluate_answer, generate_question, generate_summary
from services.openrouter import (
    ModelRefusalError,
    ServiceError,
    UsageCallback,
    create_client,
)
from services.security import InputRejectedError, SecurityRefusalError

# Constants and configuration for the AI Interview Assistant application
TECHNIQUES = {
    "zero_shot": "Zero-Shot",
    "few_shot": "Few-Shot",
    "chain_of_thought": "Chain-of-Thought / Step-by-step",
    "role_based": "Role-Based",
    "structured_output": "Structured Output",
}
# Keys for different prompting techniques
TECHNIQUE_KEYS = tuple(PROMPT_TEMPLATES)
# Approved models for the interview assistant
APPROVED_MODELS = tuple(get_args(ApprovedModel.__value__))
# Leftmost choice of every generation setting: the parameter is not sent.
DEFAULT = "Default"
# Effort levels for evaluating interview answers
EFFORTS = (DEFAULT, "none", "minimal", "low", "medium", "high", "xhigh")
# Temperature, max token, and top-p stops for model parameter tuning
TEMPERATURE_STOPS = tuple(round(step * 0.05, 2) for step in range(21))
# Temperature stops for model parameter tuning
MAX_TOKEN_STOPS = tuple(range(250, 8001, 250))
# Max token stops for model parameter tuning
TOP_P_STOPS = tuple(round(step * 0.05, 2) for step in range(1, 21))
# Top-p stops for model parameter tuning
SKILL_SUGGESTIONS = (
    "Python",
    "Java",
    "Go",
    "SQL",
    "PostgreSQL",
    "REST APIs",
    "Kafka",
    "Docker",
    "Kubernetes",
    "Distributed systems",
)
# view -> (Material symbol, title, description, checklist)
CONTEXT_PANELS: dict[str, tuple[str, str, str, tuple[str, ...]]] = {
    "configuration": (
        "assignment",
        "Interview Configuration",
        "Personalize your backend engineering interview experience.",
        (
            "Define interview criteria",
            "Generate tailored questions",
            "Get AI feedback",
            "Identify knowledge gaps",
        ),
    ),
    "interview": (
        "forum",
        "Mock Interview",
        "Answer technical questions and receive AI-generated feedback.",
        (
            "Personalized questions",
            "Structured evaluation",
            "Constructive feedback",
            "Follow-up questions",
        ),
    ),
    "results": (
        "bar_chart",
        "Interview Results",
        "Review your performance, strengths and areas for improvement.",
        (
            "Overall performance",
            "Topic-by-topic results",
            "Key takeaways",
            "Recommended study topics",
        ),
    ),
    "settings": (
        "settings",
        "Developer Settings",
        "Configure the LLM and prompting behaviour for your interview.",
        (
            "Select LLM model",
            "Choose prompting technique",
            "Tune model parameters",
            "Keep separate from user controls",
        ),
    ),
}
# Branding and avatar HTML templates
BRAND = """
<div class="brand">
  <div class="brand-badge" aria-hidden="true"></div>
  <div>
    <div class="brand-title">AI Interview Assistant</div>
    <div class="brand-subtitle">Backend Engineering · Interview Preparation</div>
  </div>
</div>
"""
# Avatar HTML template
AVATAR = '<div class="avatar"><span class="msr" aria-hidden="true">{icon}</span></div>'

# Layout containers are targeted through the st-key-* classes Streamlit adds for
# keyed containers. Icons use the Material Symbols Rounded font Streamlit loads.
STYLES = """
<style>
[data-testid="stMainBlockContainer"] {
    max-width: 1180px;
    padding: 4.75rem 1.5rem 2rem;
}
.msr {
    font-family: "Material Symbols Rounded";
    font-weight: 400;
    font-style: normal;
    line-height: 1;
    letter-spacing: normal;
    text-transform: none;
    white-space: nowrap;
    direction: ltr;
    font-feature-settings: "liga";
    -webkit-font-smoothing: antialiased;
    user-select: none;
}

/* Header */
.st-key-app-header {
    padding: 12px 18px;
    background: #FFFFFF;
    border: 1px solid #DDE2ED;
    border-radius: 14px;
    box-shadow: 0 1px 3px rgba(23, 33, 61, 0.05);
}
.brand {
    display: flex;
    align-items: center;
    gap: 12px;
}
.brand-badge {
    width: 44px;
    height: 44px;
    flex: 0 0 44px;
    /* st.html strips inline SVG, so the four-point star is a background image. */
    background: #4338CA url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath fill='%23FFFFFF' d='M12 2c.9 5.9 4.1 9.1 10 10-5.9.9-9.1 4.1-10 10-.9-5.9-4.1-9.1-10-10 5.9-.9 9.1-4.1 10-10z'/%3E%3Ccircle cx='12' cy='12' r='1.7' fill='%234338CA'/%3E%3C/svg%3E") center / 26px 26px no-repeat;
    border-radius: 11px;
    box-shadow: 0 4px 10px rgba(67, 56, 202, 0.22);
}
.brand-title {
    color: #17213D;
    font-size: 20px;
    font-weight: 700;
    line-height: 1.2;
}
.brand-subtitle {
    margin-top: 2px;
    color: #667085;
    font-size: 13px;
    line-height: 1.3;
}

/* Top navigation */
.st-key-top-nav button {
    min-height: 36px;
    padding: 6px 14px;
    border: 1px solid transparent;
    border-radius: 9px;
    box-shadow: none;
}
.st-key-top-nav button p {
    font-size: 14px;
    font-weight: 600;
}
.st-key-top-nav button[kind="primary"],
.st-key-top-nav button[kind="primary"]:hover,
.st-key-top-nav button[kind="primary"]:focus-visible {
    color: #4338CA;
    background: #E8E8FF;
    border-color: #E8E8FF;
}
.st-key-top-nav button[kind="tertiary"] {
    color: #17213D;
}
.st-key-top-nav button[kind="tertiary"]:hover:not(:disabled) {
    color: #4338CA;
    background: #F1F2FB;
}
.st-key-top-nav button[kind="tertiary"]:disabled {
    color: #98A2B3;
}

/* Body: joined context and content panels of equal height */
.st-key-app-body {
    align-items: stretch;
}
.st-key-context-panel {
    padding: 24px 20px;
    background: #EEF0FA;
    border: 1px solid #DDE2ED;
    border-right: 0;
    border-radius: 14px 0 0 14px;
}
.st-key-content-panel {
    padding: 24px 28px 28px;
    background: #FFFFFF;
    border: 1px solid #DDE2ED;
    border-radius: 0 14px 14px 0;
}
.context-icon {
    display: block;
    color: #4338CA;
    font-size: 34px;
}
.context-title {
    margin-top: 14px;
    color: #17213D;
    font-size: 18px;
    font-weight: 700;
    line-height: 1.25;
}
.context-text {
    margin: 10px 0 0;
    color: #475467;
    font-size: 14px;
    line-height: 1.55;
}
.context-list {
    margin-top: 20px;
}
.context-item {
    display: flex;
    align-items: center;
    gap: 9px;
    margin-bottom: 12px;
    color: #17213D;
    font-size: 14px;
    line-height: 1.35;
}
.context-list .msr {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 20px;
    height: 20px;
    flex: 0 0 20px;
    color: #3730A3;
    background: #DADDF7;
    border-radius: 50%;
    font-size: 15px;
    -webkit-text-stroke: 0.6px currentColor;
}

/* Content panel form controls */
.st-key-content-panel [data-testid="stHeading"] h3 {
    padding: 0 0 8px;
    font-size: 22px;
    font-weight: 700;
}
.st-key-content-panel [data-testid="stWidgetLabel"] p {
    color: #17213D;
    font-size: 14px;
    font-weight: 600;
}
.st-key-content-panel [data-testid="stTextInputRootElement"],
.st-key-content-panel [data-testid="stTextAreaRootElement"],
.st-key-content-panel [data-testid="stNumberInputContainer"],
.st-key-content-panel [data-testid="stSelectbox"] [role="group"],
.st-key-content-panel [data-testid="stMultiSelect"] [role="group"] {
    background: #FFFFFF;
    border-color: #D0D5E2;
}
.st-key-content-panel [data-testid="stMultiSelect"] [data-tag],
.st-key-content-panel [data-testid="stMultiSelect"] [data-tag] button {
    color: #4338CA;
    background: #E8E8FF;
}
.st-key-content-panel button[data-variant="segmented_control"] {
    min-height: 40px;
}
.st-key-content-panel button[data-variant="segmented_control"][aria-checked="true"],
.st-key-content-panel button[data-variant="segmented_control"][aria-checked="true"] p {
    color: #FFFFFF;
    background: #4338CA;
    border-color: #4338CA;
}

/* Mock interview */
.st-key-interview-heading {
    margin-bottom: -10px;
}
.question-pill {
    padding: 6px 14px;
    color: #17213D;
    background: #EEF0FA;
    border-radius: 9px;
    font-size: 14px;
    font-weight: 600;
    white-space: nowrap;
}
.progress-value {
    color: #17213D;
    font-size: 14px;
    font-weight: 600;
}
.avatar {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 38px;
    height: 38px;
    color: #4338CA;
    background: #E8E8FF;
    border-radius: 9px;
}
.avatar .msr {
    font-size: 22px;
}
[class*="st-key-message-"] > [data-testid="stLayoutWrapper"] {
    flex: 0 1 auto;
    min-width: 0;
    max-width: 82%;
}
[class*="st-key-bubble-"] {
    max-width: 100%;
    padding: 10px 14px;
    background: #EEF0FA;
    border-radius: 10px;
}
[class*="st-key-bubble-"] p {
    font-size: 14px;
}
.evaluation-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 14px;
    color: #17213D;
    font-size: 16px;
    font-weight: 700;
}
.score-pill {
    padding: 4px 12px;
    border-radius: 8px;
    font-size: 14px;
}
.score-good {
    color: #166534;
    background: #DCFCE7;
}
.score-fair {
    color: #92400E;
    background: #FEF3C7;
}
.score-poor {
    color: #991B1B;
    background: #FEE2E2;
}
.evaluation-grid {
    display: grid;
    grid-template-columns: 170px 1fr;
    gap: 10px 12px;
    color: #17213D;
    font-size: 14px;
    line-height: 1.45;
}
.evaluation-label {
    display: flex;
    align-items: center;
    align-self: start;
    gap: 8px;
    font-weight: 700;
}
.evaluation-label .msr {
    font-size: 18px;
}
.tone-good {
    color: #15803D;
}
.tone-poor {
    color: #B91C1C;
}
.tone-info {
    color: #2563EB;
}
.tone-note {
    color: #4338CA;
}
.evaluation-text {
    white-space: pre-wrap;
}
.evaluation-none {
    color: #667085;
}
.chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
}
.chip {
    padding: 2px 10px;
    color: #3730A3;
    background: #E8E8FF;
    border-radius: 999px;
    font-size: 13px;
    font-weight: 600;
}
[class*="st-key-evaluation-"] {
    border-color: #DDE2ED;
    border-radius: 12px;
}
.st-key-content-panel [data-testid="stChatInput"] > div {
    background: #FFFFFF;
    border-color: #D0D5E2;
}
.st-key-content-panel [data-testid="stChatInputSubmitButton"] {
    color: #FFFFFF;
    background: #4338CA;
}
.st-key-content-panel [data-testid="stChatInputSubmitButton"]:disabled {
    background: #A5A0E8;
}

/* Interview results */
.results-head {
    display: flex;
    align-items: center;
    gap: 14px;
    margin-bottom: 18px;
}
.results-badge {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 46px;
    height: 46px;
    flex: 0 0 46px;
    color: #FFFFFF;
    background: #16A34A;
    border-radius: 50%;
    font-size: 28px;
    -webkit-text-stroke: 1px currentColor;
}
.results-title {
    color: #17213D;
    font-size: 22px;
    font-weight: 700;
    line-height: 1.2;
}
.results-subtitle {
    margin-top: 2px;
    color: #475467;
    font-size: 14px;
}
.stat-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 14px;
}
.stat-card {
    display: flex;
    align-items: center;
    gap: 14px;
    padding: 14px 18px;
    background: #F7F8FC;
    border: 1px solid #DDE2ED;
    border-radius: 12px;
}
.stat-art {
    width: 30px;
    height: 30px;
    flex: 0 0 30px;
    background: center / contain no-repeat;
}
/* Filled artwork: the bundled icon font only has outlined glyphs. */
.art-trophy {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath fill='%234338CA' d='M19 5h-2V3H7v2H5c-1.1 0-2 .9-2 2v1c0 2.55 1.92 4.63 4.39 4.94.63 1.5 1.98 2.63 3.61 2.96V19H7v2h10v-2h-4v-3.1c1.63-.33 2.98-1.46 3.61-2.96C19.08 12.63 21 10.55 21 8V7c0-1.1-.9-2-2-2zM5 8V7h2v3.82C5.84 10.4 5 9.3 5 8zm14 0c0 1.3-.84 2.4-2 2.82V7h2v1z'/%3E%3C/svg%3E");
}
.art-list {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath fill='%234338CA' d='M4 10.5c-.83 0-1.5.67-1.5 1.5s.67 1.5 1.5 1.5 1.5-.67 1.5-1.5-.67-1.5-1.5-1.5zm0-6c-.83 0-1.5.67-1.5 1.5S3.17 7.5 4 7.5 5.5 6.83 5.5 6 4.83 4.5 4 4.5zm0 12c-.83 0-1.5.68-1.5 1.5s.68 1.5 1.5 1.5 1.5-.68 1.5-1.5-.67-1.5-1.5-1.5zM7 19h14v-2H7v2zm0-6h14v-2H7v2zm0-8v2h14V5H7z'/%3E%3C/svg%3E");
}
.art-star {
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath fill='%23F59E0B' d='M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 9.19 8.63 2 9.24l5.46 4.73L5.82 21z'/%3E%3C/svg%3E");
}
.stat-label {
    color: #17213D;
    font-size: 13px;
    font-weight: 600;
}
.stat-card:first-child {
    background: #EEF0FA;
}
.stat-value {
    color: #17213D;
    font-size: 30px;
    font-weight: 700;
    line-height: 1.15;
}
.stat-value small {
    font-size: 23px;
}
.result-card {
    padding: 16px 18px;
    color: #17213D;
    border: 1px solid #DDE2ED;
    border-radius: 12px;
    font-size: 14px;
}
.card-title {
    margin-bottom: 14px;
    color: #17213D;
    font-size: 16px;
    font-weight: 700;
}
.topic-grid {
    display: grid;
    grid-template-columns: minmax(110px, auto) 1fr auto;
    align-items: center;
    gap: 18px 14px;
}
.topic-track {
    height: 18px;
    background: #E4E7F2;
    border-radius: 5px;
    overflow: hidden;
}
.topic-fill {
    height: 100%;
    background: #4F5BD5;
    border-radius: 5px;
}
.topic-score {
    font-weight: 700;
}
.insight-card + .insight-card {
    margin-top: 12px;
}
.insight-head {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 6px;
    font-size: 15px;
    font-weight: 700;
}
.insight-head .msr {
    font-size: 22px;
}
.insight-head .dot {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 22px;
    height: 22px;
    flex: 0 0 22px;
    color: #FFFFFF;
    border-radius: 50%;
    font-size: 15px;
    -webkit-text-stroke: 0.6px currentColor;
}
.dot-good {
    background: #16A34A;
}
.dot-warn {
    background: #F59E0B;
}
.insight-body {
    padding-left: 32px;
    color: #344054;
    font-size: 13.5px;
    line-height: 1.5;
}
.bulleted > div {
    display: flex;
    gap: 8px;
}
.bulleted > div::before {
    content: "•";
}
.st-key-summary-card {
    border-color: #DDE2ED;
    border-radius: 12px;
}
.st-key-summary-card .card-title {
    margin-bottom: -8px;
}
.st-key-summary-card h1,
.st-key-summary-card h2,
.st-key-summary-card h3 {
    padding: 4px 0;
    font-size: 15px;
    font-weight: 700;
}
.st-key-summary-card p,
.st-key-summary-card li {
    font-size: 14px;
}

/* Developer settings */
.st-key-content-panel [data-testid="stWidgetLabel"] > div {
    justify-content: flex-start;
    margin-left: 6px;
}
.st-key-content-panel [data-testid="stSliderThumbValue"],
.st-key-content-panel [data-testid="stSliderTickBar"] {
    display: none;
}
.value-box {
    padding: 7px 6px;
    color: #17213D;
    background: #F4F5FA;
    border: 1px solid #DDE2ED;
    border-radius: 8px;
    font-size: 14px;
    font-weight: 600;
    text-align: center;
}
.defense-banner {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 12px 16px;
    color: #17213D;
    background: #ECFDF3;
    border: 1px solid #ABEFC6;
    border-radius: 10px;
}
.defense-banner .msr {
    flex: 0 0 auto;
    color: #15803D;
    font-size: 28px;
}
.defense-banner strong {
    font-size: 14px;
}
.defense-banner p {
    margin: 2px 0 0;
    color: #344054;
    font-size: 13px;
    line-height: 1.4;
}
.note-bar {
    display: flex;
    align-items: center;
    gap: 10px;
    padding: 10px 14px;
    color: #475467;
    background: #F4F5FA;
    border-radius: 10px;
    font-size: 12.5px;
    line-height: 1.45;
}
.note-bar .msr {
    flex: 0 0 auto;
    color: #17213D;
    font-size: 20px;
}

@media (max-width: 760px) {
    .stat-grid {
        grid-template-columns: 1fr;
    }
    .st-key-app-body {
        flex-direction: column;
    }
    .st-key-app-body > [data-testid="stLayoutWrapper"] {
        flex: 0 0 auto;
        width: 100%;
        max-width: 100%;
    }
    .st-key-context-panel {
        border-right: 1px solid #DDE2ED;
        border-bottom: 0;
        border-radius: 14px 14px 0 0;
    }
    .st-key-content-panel {
        border-radius: 0 0 14px 14px;
    }
}
</style>
"""


def _initial_model() -> str:
    """Return the initial model to use based on the configuration and approved models.
    If the configured model is not approved, the first approved model is returned.
    Raises:
        RuntimeError: If no approved models are available.
    returns:
        The initial model to use.
    """
    try:
        configured = Settings().openrouter_model
    except (ValidationError, OSError):
        configured = ""
    return configured if configured in APPROVED_MODELS else APPROVED_MODELS[0]


def initialize_state() -> None:
    """Initialize the session state with default values.

    This function sets up the default values for various session state keys
    used throughout the AI Interview Assistant application.
    """
    defaults: dict[str, Any] = {
        "view": "configuration",
        "interview_config": None,
        "applied_settings": {
            "model": _initial_model(),
            "temperature": None,
            "max_tokens": None,
            "top_p": None,
            "reasoning_effort": None,
        },
        "applied_technique": "few_shot",
        "active_settings": None,
        "active_technique": None,
        "current_question": None,
        "current_question_cost": None,
        "completed_turns": [],
        "pending_answer": None,
        "summary": None,
        "summary_attempted": False,
        "status": "not_started",
        "action_error": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _normalize_skills(values: Iterable[str]) -> list[str]:
    """Normalize a list of skill strings by splitting on commas, trimming whitespace, and removing duplicates.

    Args:
        values: An iterable of skill strings.

    Returns:
        A list of unique, normalized skill strings.
    """
    skills: list[str] = []
    seen: set[str] = set()
    for value in values:
        for part in value.split(","):
            skill = " ".join(part.split())
            marker = skill.casefold()
            if skill and marker not in seen:
                skills.append(skill)
                seen.add(marker)
    return skills


def _action_error(action: str, exc: Exception) -> str:
    """Generate an error message for a given action and exception.

    Args:
        action: The action being performed when the error occurred.
        exc: The exception that was raised.

    Returns:
        A user-friendly error message.
    """
    if isinstance(
        exc,
        (InputRejectedError, SecurityRefusalError, ModelRefusalError, ServiceError),
    ):
        return str(exc)
    if isinstance(exc, ValidationError):
        return f"{action} could not be completed because the configuration is invalid."
    return f"{action} could not be completed. Check the setup and try again."


def _run_with_client[T](operation: Callable[[OpenAI], T]) -> T:
    """Run an operation with an OpenAI client.

    Args:
        operation: A callable that takes an OpenAI client and returns a result.

    Returns:
        The result of the operation.
    """
    with create_client(Settings()) as client:
        return operation(client)


def _record_cost(costs: list[float | None]) -> UsageCallback:
    """Return a usage callback that appends the cost of each request to costs.

    Args:
        costs: The list that collects the cost of every request.

    Returns:
        A callback for the service functions' usage parameter.
    """

    def record(
        _prompt: int | None, _completion: int | None, cost: float | None
    ) -> None:
        costs.append(cost)

    return record


def _sum_costs(costs: list[float | None]) -> float | None:
    """Total the known request costs.

    Args:
        costs: The costs of the requests that made up one step.

    Returns:
        The total in USD, or None when no request ran or any cost is unknown.
    """
    if not costs or any(cost is None for cost in costs):
        return None
    return sum(cost for cost in costs if cost is not None)


def _format_cost(cost: float | None) -> str:
    """Format a cost in USD for display.

    Args:
        cost: The cost in USD, or None when it is unknown.

    Returns:
        A display string for the cost.
    """
    if cost is None:
        return "Cost unavailable"
    return f"Cost: ${cost:.6f}"


def _active_config() -> InterviewConfig:
    """Retrieve the active interview configuration from the session state.

    Returns:
        The active InterviewConfig instance.

    Raises:
        RuntimeError: If no active interview configuration is found.
    """
    config = st.session_state.interview_config
    if not isinstance(config, InterviewConfig):
        raise RuntimeError("No active interview configuration.")
    return config


def _active_model_settings() -> ModelSettings:
    """Retrieve the active model settings from the session state.

    Returns:
        The active ModelSettings instance.

    Raises:
        RuntimeError: If no active model settings are found.
    """
    return ModelSettings.model_validate(st.session_state.active_settings)


def _history() -> list[dict[str, Any]]:
    """Retrieve the interview history from the session state.

    Returns:
        A list of completed interview turns.
    """
    return list(st.session_state.completed_turns)


def _set_view(view: str) -> None:
    """Set the current view in the session state and rerun the app.

    Args:
        view: The view to set as active.
    """
    st.session_state.view = view
    st.rerun()


def _reset_interview() -> None:
    """Reset the interview session state to its initial values and rerun the app.

    This function clears all relevant session state keys related to the interview,
    including the configuration, settings, current question, completed turns, and
    status, and then triggers a rerun of the app.
    Raises:
        RuntimeError: If the session state cannot be reset.
    Returns:
        None.
    """
    st.session_state.interview_config = None
    st.session_state.active_settings = None
    st.session_state.active_technique = None
    st.session_state.current_question = None
    st.session_state.current_question_cost = None
    st.session_state.completed_turns = []
    st.session_state.pending_answer = None
    st.session_state.summary = None
    st.session_state.summary_attempted = False
    st.session_state.status = "not_started"
    st.session_state.action_error = None
    st.session_state.view = "configuration"
    st.rerun()


def _nav_button(label: str, view: str, icon: str, *, disabled: bool = False) -> None:
    """Render a navigation button in the top navigation bar.

    Args:
        label: The text label for the button.
        view: The view to switch to when the button is clicked.
        icon: The icon to display on the button.
        disabled: Whether the button should be disabled.

    Returns:
        None.
    """
    if st.button(
        label,
        key=f"nav-{view}",
        icon=icon,
        type="primary" if st.session_state.view == view else "tertiary",
        disabled=disabled,
    ):
        _set_view(view)


def render_header() -> None:
    """Render the application header with branding and navigation buttons.
    Returns:
        None.
    """
    active = st.session_state.status != "not_started"
    complete = st.session_state.status == "complete"
    with st.container(
        key="app-header",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        st.html(BRAND, width="content")
        with st.container(
            key="top-nav",
            horizontal=True,
            horizontal_alignment="right",
            vertical_alignment="center",
            width="content",
        ):
            _nav_button(
                "Configuration", "configuration", ":material/tune:", disabled=active
            )
            _nav_button(
                "Interview",
                "interview",
                ":material/forum:",
                disabled=not active or complete,
            )
            _nav_button(
                "Results", "results", ":material/bar_chart:", disabled=not complete
            )
            _nav_button("Settings", "settings", ":material/settings:")


def render_context_panel(view: str) -> None:
    """Render the context panel for the given view.

    Args:
        view: The current view to render the context for.
    Returns:
        None.
    """
    icon, title, description, items = CONTEXT_PANELS[view]
    checklist = "".join(
        '<div class="context-item" role="listitem">'
        f'<span class="msr" aria-hidden="true">check</span>{escape(item)}</div>'
        for item in items
    )
    st.html(f"""
        <span class="msr context-icon" aria-hidden="true">{icon}</span>
        <div class="context-title">{escape(title)}</div>
        <p class="context-text">{escape(description)}</p>
        <div class="context-list" role="list">{checklist}</div>
        """)

    if st.session_state.status not in ("not_started", "complete") and st.button(
        "Reset Interview", icon=":material/refresh:", width="stretch"
    ):
        _reset_interview()


def _model_snapshot() -> tuple[ModelSettings, str]:
    """Return a snapshot of the model settings and technique from the session state.
    Returns:
        A tuple containing the ModelSettings instance and the technique string.
    """
    model = ModelSettings.model_validate(st.session_state.applied_settings)
    return model, st.session_state.applied_technique


def _start_interview(config: InterviewConfig) -> None:
    """Start the interview process with the given configuration.
    Args:
        config: An InterviewConfig instance containing the interview settings.
    Raises:
        RuntimeError: If the interview cannot be started due to an error.
    Returns:
        None.
    """
    model, technique = _model_snapshot()
    costs: list[float | None] = []
    try:
        with st.spinner("Generating your first interview question..."):
            question = _run_with_client(
                lambda client: generate_question(
                    client,
                    config,
                    model,
                    technique,
                    usage=_record_cost(costs),
                )
            )
    except Exception as exc:
        st.session_state.action_error = _action_error("Interview start", exc)
        return

    st.session_state.interview_config = config
    st.session_state.active_settings = model.model_dump()
    st.session_state.active_technique = technique
    st.session_state.current_question = question
    st.session_state.current_question_cost = _sum_costs(costs)
    st.session_state.completed_turns = []
    st.session_state.pending_answer = None
    st.session_state.summary = None
    st.session_state.summary_attempted = False
    st.session_state.status = "awaiting_answer"
    st.session_state.action_error = None
    st.session_state.view = "interview"
    st.rerun()


def render_configuration() -> None:
    """Render the interview configuration form and handle submission.
    Raises:
        RuntimeError: If the interview cannot be started due to an error.
    Returns:
        None.
    """
    st.subheader("Configure Your Interview", anchor=False)

    if st.session_state.action_error:
        st.error(st.session_state.action_error, icon=":material/error:")

    with st.form("interview_configuration", border=False):
        job_title = st.text_input(
            "Job title",
            placeholder="e.g. Backend Software Engineer",
            max_chars=150,
        )
        seniority_column, difficulty_column = st.columns(2)
        with seniority_column:
            seniority = st.selectbox(
                "Seniority level",
                ("Junior", "Mid-Level", "Senior", "Lead"),
                index=2,
            )
        with difficulty_column:
            difficulty = st.selectbox(
                "Difficulty level", ("Easy", "Medium", "Hard"), index=2
            )

        selected_skills = st.multiselect(
            "Technical skills",
            SKILL_SUGGESTIONS,
            accept_new_options=True,
            placeholder="Choose skills or type your own",
        )

        type_column, personality_column = st.columns(2)
        with type_column:
            interview_type = st.selectbox(
                "Interview type",
                ("Technical", "Behavioural", "HR", "General", "System Design"),
            )
        with personality_column:
            persona = st.selectbox(
                "Interviewer personality", ("Friendly", "Neutral", "Strict"), index=1
            )

        questions_column, feedback_column = st.columns(2)
        with questions_column:
            question_count = st.selectbox(
                "Number of questions", tuple(range(1, 21)), index=4
            )
        with feedback_column:
            response_length = st.segmented_control(
                "Feedback detail",
                ("Concise", "Detailed"),
                default="Detailed",
                required=True,
                width="stretch",
            )
        job_description = st.text_area(
            "Job description (optional)",
            max_chars=12000,
            placeholder="Paste the job description here (optional)...",
        )
        submitted = st.form_submit_button(
            "Start Interview",
            icon=":material/play_arrow:",
            type="primary",
            width="stretch",
        )

    if not submitted:
        return

    skills = _normalize_skills(selected_skills)
    try:
        config = InterviewConfig(
            job_title=job_title,
            seniority=seniority,
            skills=skills,
            interview_type=interview_type,
            difficulty=difficulty,
            persona=persona,
            question_count=int(question_count),
            response_length="Concise" if response_length == "Concise" else "Detailed",
            job_description=job_description.strip() or None,
        )
    except ValidationError:
        st.error(
            "Enter a job title and at least one technical skill before starting.",
            icon=":material/error:",
        )
        return

    _start_interview(config)
    if st.session_state.action_error:
        st.error(st.session_state.action_error, icon=":material/error:")


def _message(key: str, speaker: str, text: str, *, candidate: bool = False) -> None:
    """Render one chat bubble; the candidate's sits on the right.
    Args:
        key: A unique key for the message container.
        speaker: The name of the speaker (e.g., "AI Interviewer" or "Candidate").
        text: The message text to display.
        candidate: Whether the message is from the candidate (True) or interviewer (False).
    Returns:
        None.
    """
    avatar = AVATAR.format(icon="person" if candidate else "smart_toy")
    with st.container(
        key=f"message-{key}",
        horizontal=True,
        horizontal_alignment="right" if candidate else "left",
        wrap=False,
    ):
        if not candidate:
            st.html(avatar, width="content")
        with st.container(key=f"bubble-{key}", gap=None, width="content"):
            st.markdown(f"**{speaker}**")
            st.markdown(text)
        if candidate:
            st.html(avatar, width="content")


def _lines(items: list[str]) -> str:
    """Render a list of items as HTML lines, or a placeholder if empty.
    Args:
        items: A list of strings to render.
    Returns:
        A string of HTML representing the items or a placeholder if the list is empty.
    """
    if not items:
        return '<span class="evaluation-none">None identified</span>'
    return "".join(f"<div>{escape(item)}</div>" for item in items)


def _render_feedback(key: str, feedback: InterviewFeedback) -> None:
    """Render the feedback for a completed interview turn.
    Args:
        key: A unique key for the feedback container.
        feedback: An InterviewFeedback instance containing the evaluation details.
    Returns:
        None.
    """
    tone = "good" if feedback.score >= 7 else "fair" if feedback.score >= 4 else "poor"
    chips = "".join(
        f'<span class="chip">{escape(concept)}</span>'
        for concept in feedback.missing_concepts
    )
    with st.container(key=f"evaluation-{key}", border=True):
        st.html(f"""
            <div class="evaluation-head">
              <span>Answer Evaluation</span>
              <span class="score-pill score-{tone}">Score: {feedback.score}/10</span>
            </div>
            <div class="evaluation-grid">
              <div class="evaluation-label">
                <span class="msr tone-good" aria-hidden="true">check_circle</span>
                Strengths
              </div>
              <div>{_lines(feedback.strengths)}</div>
              <div class="evaluation-label">
                <span class="msr tone-poor" aria-hidden="true">error</span>
                Weaknesses
              </div>
              <div>{_lines(feedback.weaknesses)}</div>
              <div class="evaluation-label">
                <span class="msr tone-info" aria-hidden="true">info</span>
                Missing concepts
              </div>
              <div class="chips">{chips or _lines([])}</div>
              <div class="evaluation-label">
                <span class="msr tone-note" aria-hidden="true">rate_review</span>
                Feedback
              </div>
              <div class="evaluation-text">{escape(feedback.feedback)}</div>
            </div>
            """)
        with st.expander("View improved answer"):
            st.markdown(feedback.improved_answer)
            if feedback.follow_up_question:
                st.caption(f"Possible follow-up: {feedback.follow_up_question}")


def _render_history() -> None:
    """Render the history of completed interview turns.
    Returns:
        None.
    """
    for index, value in enumerate(st.session_state.completed_turns, start=1):
        turn = CompletedTurn.model_validate(value)
        _message(f"question-{index}", "AI Interviewer", turn.question.question)
        _message(f"answer-{index}", "Candidate", turn.answer, candidate=True)
        _render_feedback(str(index), turn.feedback)
        st.caption(_format_cost(turn.cost_usd))


def _request_next_question() -> None:
    """Update the interview state; the caller redraws the page.
    Raises:
        RuntimeError: If the next question cannot be generated due to an error.
    Returns:
        None.
    """
    config = _active_config()
    model = _active_model_settings()
    technique = st.session_state.active_technique
    costs: list[float | None] = []
    try:
        with st.spinner("Generating the next question..."):
            question = _run_with_client(
                lambda client: generate_question(
                    client,
                    config,
                    model,
                    technique,
                    _history(),
                    usage=_record_cost(costs),
                )
            )
    except Exception as exc:
        st.session_state.status = "awaiting_next_question"
        st.session_state.current_question = None
        st.session_state.current_question_cost = None
        st.session_state.action_error = _action_error(
            "Next-question generation",
            exc,
        )
        return

    st.session_state.current_question = question
    st.session_state.current_question_cost = _sum_costs(costs)
    st.session_state.status = "awaiting_answer"
    st.session_state.action_error = None


def _evaluate_pending_answer() -> None:
    """Update the interview state; the caller redraws the page.
    Raises:
        RuntimeError: If the answer cannot be evaluated due to an error.
    Returns:
        None.
    """
    question = st.session_state.current_question
    answer = st.session_state.pending_answer
    if not isinstance(question, InterviewQuestion) or not isinstance(answer, str):
        st.session_state.action_error = "The submitted answer is no longer available."
        return

    eval_costs: list[float | None] = []
    try:
        with st.spinner("Evaluating your answer..."):
            feedback = _run_with_client(
                lambda client: evaluate_answer(
                    client,
                    _active_config(),
                    _active_model_settings(),
                    st.session_state.active_technique,
                    question,
                    answer,
                    _history(),
                    usage=_record_cost(eval_costs),
                )
            )
    except Exception as exc:
        st.session_state.action_error = _action_error("Answer evaluation", exc)
        if isinstance(
            exc, (InputRejectedError, SecurityRefusalError, ModelRefusalError)
        ):
            # Retrying a refused answer cannot succeed; let the candidate rephrase.
            st.session_state.pending_answer = None
        return

    turn_cost = _sum_costs(
        [st.session_state.current_question_cost, _sum_costs(eval_costs)]
    )
    st.session_state.completed_turns.append(
        CompletedTurn(
            question=question,
            answer=answer,
            feedback=feedback,
            cost_usd=turn_cost,
        ).model_dump(mode="json")
    )
    st.session_state.pending_answer = None
    st.session_state.current_question = None
    st.session_state.current_question_cost = None
    st.session_state.action_error = None

    completed = len(st.session_state.completed_turns)
    target = _active_config().question_count
    if completed >= target:
        st.session_state.status = "complete"
        st.session_state.summary = None
        st.session_state.summary_attempted = False
        st.session_state.view = "results"
        return

    st.session_state.status = "awaiting_next_question"
    _request_next_question()


def render_interview() -> None:
    """Render the interview interface, including the current question, answer input, and feedback.
    Raises:
        RuntimeError: If the interview cannot be rendered due to an error.
    Returns:
        None.
    """
    if not isinstance(st.session_state.interview_config, InterviewConfig):
        st.info("Start an interview from Configuration.")
        return

    config = st.session_state.interview_config
    completed = len(st.session_state.completed_turns)
    total = config.question_count
    with st.container(
        key="interview-heading",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        st.subheader("Mock Interview", anchor=False, width="content")
        st.html(
            f'<div class="question-pill">Question {min(completed + 1, total)} '
            f"of {total}</div>",
            width="content",
        )
    st.caption(f"{config.seniority} · {config.job_title} · {config.difficulty}")
    with st.container(
        key="interview-progress", horizontal=True, vertical_alignment="center"
    ):
        st.progress(completed / total)
        st.html(
            f'<div class="progress-value">{round(100 * completed / total)}%</div>',
            width="content",
        )

    if st.session_state.action_error:
        st.error(st.session_state.action_error, icon=":material/error:")

    _render_history()

    question = st.session_state.current_question
    if isinstance(question, InterviewQuestion):
        _message(
            "current",
            "Next question" if completed else "AI Interviewer",
            question.question,
        )

    pending = st.session_state.pending_answer
    if isinstance(pending, str):
        _message("pending", "Candidate", pending, candidate=True)
        if st.button(
            "Retry Answer Evaluation",
            icon=":material/refresh:",
            type="primary",
        ):
            _evaluate_pending_answer()
            st.rerun()

    if st.session_state.status == "awaiting_next_question":
        st.warning(
            "Your evaluated answer is saved. Only the next question needs to be "
            "generated.",
            icon=":material/info:",
        )
        if st.button(
            "Retry Next Question",
            icon=":material/refresh:",
            type="primary",
        ):
            _request_next_question()
            st.rerun()
        return

    if (
        st.session_state.status == "awaiting_answer"
        and pending is None
        and isinstance(question, InterviewQuestion)
    ):
        answer = st.chat_input("Type your answer here...")
        if answer:
            st.session_state.pending_answer = answer
            st.session_state.action_error = None
            _evaluate_pending_answer()
            st.rerun()


def _try_generate_summary() -> None:
    """Attempt to generate a summary of the interview performance.
    Raises:
        RuntimeError: If the summary cannot be generated due to an error.
    Returns:
        None.
    """
    st.session_state.summary_attempted = True
    try:
        with st.spinner("Summarizing your interview performance..."):
            summary = _run_with_client(
                lambda client: generate_summary(
                    client,
                    _active_config(),
                    _active_model_settings(),
                    st.session_state.active_technique,
                    _history(),
                )
            )
    except Exception as exc:
        st.session_state.action_error = _action_error("Summary generation", exc)
        return
    st.session_state.summary = summary
    st.session_state.action_error = None


def _stat(art: str, label: str, value: str) -> str:
    """Render a statistic card with an icon, label, and value.
    Args:
        art: The icon name to display (e.g., "trophy", "list", "star").
        label: The label for the statistic.
        value: The value of the statistic to display.
    Returns:
        A string of HTML representing the statistic card.
    """
    return f"""
        <div class="stat-card">
          <span class="stat-art art-{art}" aria-hidden="true"></span>
          <div>
            <div class="stat-label">{label}</div>
            <div class="stat-value">{value}</div>
          </div>
        </div>"""


def _insight(
    badge: str, title: str, items: list[str], *, bulleted: bool = False
) -> str:
    """Render an insight card with a badge, title, and list of items.
    Args:
        badge: The HTML string for the badge icon.
        title: The title of the insight.
        items: A list of strings representing the insight items.
        bulleted: Whether to render the items as a bulleted list.
    Returns:
        A string of HTML representing the insight card.
    """
    return f"""
        <div class="result-card insight-card">
          <div class="insight-head">{badge}{title}</div>
          <div class="insight-body{" bulleted" if bulleted else ""}">{_lines(items)}</div>
        </div>"""


def render_results() -> None:
    """Render the results of the completed interview, including scores, feedback, and summary.
    Raises:
        RuntimeError: If the results cannot be rendered due to an error.
    Returns:
        None.
    """
    if st.session_state.status != "complete":
        st.info("Results become available after the interview is completed.")
        return

    turns = [
        CompletedTurn.model_validate(value)
        for value in st.session_state.completed_turns
    ]
    scores = [turn.feedback.score for turn in turns]
    config = _active_config()
    overall = f"{round(mean(scores), 1)}<small>/10</small>" if scores else "N/A"
    best = f"{max(scores)}<small>/10</small>" if scores else "N/A"
    answered = f"{len(scores)}<small>/{config.question_count}</small>"
    st.html(f"""
        <div class="results-head">
          <span class="msr results-badge" aria-hidden="true">check</span>
          <div>
            <div class="results-title">Interview Completed</div>
            <div class="results-subtitle">
              {escape(config.seniority)} · {escape(config.job_title)}
            </div>
          </div>
        </div>
        <div class="stat-grid">
          {_stat("trophy", "Overall score", overall)}
          {_stat("list", "Questions", answered)}
          {_stat("star", "Best score", best)}
        </div>
        """)

    topics: dict[str, list[int]] = defaultdict(list)
    for turn in turns:
        topics[turn.question.category].append(turn.feedback.score)
    rows = "".join(
        f"<div>{escape(topic)}</div>"
        '<div class="topic-track">'
        f'<div class="topic-fill" style="width: {mean(values) * 10:.0f}%"></div>'
        "</div>"
        f'<div class="topic-score">{round(mean(values), 1):g}</div>'
        for topic, values in topics.items()
    )
    strengths = list(dict.fromkeys(s for t in turns for s in t.feedback.strengths))
    weaknesses = list(dict.fromkeys(w for t in turns for w in t.feedback.weaknesses))
    study_topics = list(
        dict.fromkeys(c for t in turns for c in t.feedback.missing_concepts)
    )

    topic_column, insight_column = st.columns([1.5, 1])
    with topic_column:
        st.html(f"""
            <div class="result-card">
              <div class="card-title">Performance by topic</div>
              <div class="topic-grid">{rows}</div>
            </div>
            """)
        if st.button(
            "Start New Interview",
            icon=":material/refresh:",
            type="primary",
            width="stretch",
        ):
            _reset_interview()
    with insight_column:
        st.html(
            _insight(
                '<span class="msr dot dot-good" aria-hidden="true">check</span>',
                "Technical strengths",
                strengths,
            )
            + _insight(
                '<span class="msr dot dot-warn" aria-hidden="true">priority_high</span>',
                "Areas for improvement",
                weaknesses,
            )
            + _insight(
                '<span class="msr tone-note" aria-hidden="true">menu_book</span>',
                "Recommended study topics",
                study_topics,
                bulleted=True,
            )
        )

    if st.session_state.summary is None and not st.session_state.summary_attempted:
        _try_generate_summary()

    if st.session_state.summary:
        with st.container(key="summary-card", border=True):
            st.html('<div class="card-title">Interview summary</div>')
            st.markdown(st.session_state.summary)
    elif st.session_state.summary_attempted:
        st.warning(
            "The numerical results are complete, but the qualitative summary is "
            "unavailable.",
            icon=":material/warning:",
        )
        if st.session_state.action_error:
            st.error(st.session_state.action_error, icon=":material/error:")
        if st.button(
            "Retry Summary",
            icon=":material/refresh:",
            type="primary",
        ):
            _try_generate_summary()
            st.rerun()

    st.html("""
        <div class="note-bar">
          <span class="msr" aria-hidden="true">info</span>
          <span>AI feedback is advisory and may contain errors. It is not a hiring
          decision.</span>
        </div>
        """)


def _parameter_slider(
    label: str,
    key: str,
    stops: Sequence[float],
    applied: float | None,
    help_text: str,
) -> float | None:
    """Render a slider whose leftmost stop leaves the parameter to the provider.

    Args:
        label: The label for the slider.
        key: A unique key for the slider widget.
        stops: A sequence of float values representing the slider stops.
        applied: The currently applied value for the parameter, or None if not set.
        help_text: Help text to display for the slider.
    Returns:
        The selected value from the slider, or None if the default option is selected.
    """
    current: str | float = DEFAULT
    if applied is not None:
        current = min(stops, key=lambda stop: abs(stop - applied))
    options: list[str | float] = [DEFAULT, *stops]
    slider_column, value_column = st.columns([8, 1], vertical_alignment="bottom")
    with slider_column:
        value = st.select_slider(label, options, value=current, key=key, help=help_text)
    with value_column:
        st.html(f'<div class="value-box">{escape(str(value))}</div>')
    return None if value == DEFAULT else float(value)


def render_developer_settings() -> None:
    """Render the developer settings interface, allowing users to adjust model and generation parameters.
    Raises:
        RuntimeError: If the developer settings cannot be applied due to an error.
    Returns:
        None.
    """
    st.subheader("Developer Settings", anchor=False)
    st.caption("Adjust the model, prompting technique and generation parameters.")

    if st.session_state.status != "not_started":
        st.info(
            "Your current interview keeps its original model and prompt settings. "
            "Changes here apply only after you start a new interview.",
            icon=":material/info:",
        )

    applied = st.session_state.applied_settings
    default_model = _initial_model()
    model_column, technique_column = st.columns(2)
    with model_column:
        model = st.selectbox(
            "LLM model",
            APPROVED_MODELS,
            index=APPROVED_MODELS.index(applied["model"]),
            format_func=lambda name: (
                f"{name} (default)" if name == default_model else name
            ),
        )
    with technique_column:
        technique_label = st.selectbox(
            "Prompting technique",
            [TECHNIQUES[key] for key in TECHNIQUE_KEYS],
            index=TECHNIQUE_KEYS.index(st.session_state.applied_technique),
        )

    temperature = _parameter_slider(
        "Temperature",
        "setting-temperature",
        TEMPERATURE_STOPS,
        applied["temperature"],
        "Controls randomness; lower is more predictable. "
        "Default leaves it to the provider.",
    )
    max_tokens = _parameter_slider(
        "Max output tokens",
        "setting-max-tokens",
        MAX_TOKEN_STOPS,
        applied["max_tokens"],
        "Upper limit on the length of each response. Default sets no explicit limit.",
    )
    top_p = _parameter_slider(
        "Top-p",
        "setting-top-p",
        TOP_P_STOPS,
        applied["top_p"],
        "Nucleus sampling: restricts choices to the most likely tokens. "
        "Default leaves it to the provider.",
    )
    reasoning_effort = st.selectbox(
        "Reasoning effort",
        EFFORTS,
        index=EFFORTS.index(applied["reasoning_effort"] or DEFAULT),
        help="How much reasoning the model applies, where the model supports it.",
    )

    st.html("""
        <div class="defense-banner">
          <span class="msr" aria-hidden="true">verified_user</span>
          <div>
            <strong>Defensive prompting enabled</strong>
            <p>Keeps the application focused on interview preparation and resists
            misuse.</p>
          </div>
        </div>
        """)

    note_column, apply_column = st.columns([2.6, 1], vertical_alignment="center")
    with note_column:
        st.html("""
            <div class="note-bar">
              <span class="msr" aria-hidden="true">info</span>
              <span><strong>Note:</strong> Parameter availability (e.g., reasoning
              effort) depends on the selected model and may vary across providers.
              Unsupported values are rejected, not silently ignored.</span>
            </div>
            """)
    with apply_column:
        applied_clicked = st.button(
            "Apply Settings",
            icon=":material/check:",
            type="primary",
            width="stretch",
        )

    if not applied_clicked:
        return

    try:
        new_settings = ModelSettings(
            model=model,
            temperature=temperature,
            max_tokens=int(max_tokens) if max_tokens is not None else None,
            top_p=top_p,
            reasoning_effort=cast(
                Effort | None,
                None if reasoning_effort == DEFAULT else reasoning_effort,
            ),
        )
    except ValidationError:
        st.error("One or more developer settings are invalid.", icon=":material/error:")
        return

    st.session_state.applied_settings = new_settings.model_dump()
    label_to_key = {label: key for key, label in TECHNIQUES.items()}
    st.session_state.applied_technique = label_to_key[technique_label]
    st.success(
        "Settings applied. They will be used by the next interview.",
        icon=":material/check_circle:",
    )


def main() -> None:
    st.set_page_config(
        page_title="AI Interview Assistant",
        page_icon=":material/auto_awesome:",
        layout="wide",
    )
    initialize_state()
    st.html(STYLES)
    render_header()

    views = {
        "configuration": render_configuration,
        "interview": render_interview,
        "results": render_results,
        "settings": render_developer_settings,
    }
    view = st.session_state.view if st.session_state.view in views else "configuration"
    with st.container(key="app-body", horizontal=True, gap=None, wrap=False):
        with st.container(key="context-panel", width=268):
            render_context_panel(view)
        with st.container(key="content-panel"):
            views[view]()


if __name__ == "__main__":
    main()
