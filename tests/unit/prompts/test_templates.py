from prompts.templates import (
    FEW_SHOT_EXAMPLES,
    INTERVIEW_TASKS,
    OUTPUT_FORMATS,
    PROMPT_TEMPLATES,
    REASONING_STEPS,
)


def test_task_guidance_maps_cover_the_same_supported_tasks() -> None:
    task_keys = set(INTERVIEW_TASKS)

    assert set(FEW_SHOT_EXAMPLES) == task_keys
    assert set(REASONING_STEPS) == task_keys
    assert set(OUTPUT_FORMATS) == task_keys


def test_prompt_templates_have_task_placeholder() -> None:
    assert PROMPT_TEMPLATES
    assert all("{task}" in template for template in PROMPT_TEMPLATES.values())


def test_task_guidance_is_not_empty() -> None:
    for guidance in (
        INTERVIEW_TASKS,
        FEW_SHOT_EXAMPLES,
        REASONING_STEPS,
        OUTPUT_FORMATS,
    ):
        assert all(value.strip() for value in guidance.values())
