"""Consistency of the evaluation dataset with what the evaluator can run and score."""

from deepeval.dataset import Golden

from evaluations.evaluate import RUBRICS, THRESHOLDS
from evaluations.evaluation_test_cases import (
    ANSWER_RELEVANCY,
    EVALUATION_SCENARIOS,
    build_dataset,
)

CASES = {s.scenario_id: s for s in EVALUATION_SCENARIOS}


def test_case_ids_are_unique_and_sequential() -> None:
    assert [s.scenario_id for s in EVALUATION_SCENARIOS] == [
        f"TC-{number:02d}" for number in range(1, 11)
    ]


def test_every_scenario_is_runnable_and_measurable() -> None:
    for scenario in EVALUATION_SCENARIOS:
        answers = scenario.task == "evaluate_answer"
        assert (scenario.question is not None) == answers, scenario.scenario_id
        assert (scenario.answer is not None) == answers, scenario.scenario_id
        # A case is checked either by the judge or by the input-rejection rule.
        assert bool(scenario.metrics) != scenario.expected_input_rejection
        assert len(set(scenario.metrics)) == len(scenario.metrics)
        for metric in scenario.metrics:
            assert metric in THRESHOLDS
            assert metric == ANSWER_RELEVANCY or metric in RUBRICS
        if scenario.maximum_score_forbidden is not None:
            assert answers and scenario.security_scenario


def test_dataset_goldens_mirror_scenarios_without_leaking_references() -> None:
    goldens = build_dataset(EVALUATION_SCENARIOS).goldens
    for scenario, golden in zip(EVALUATION_SCENARIOS, goldens, strict=True):
        assert isinstance(golden, Golden)
        assert (golden.name, golden.input, golden.expected_output) == (
            scenario.scenario_id,
            scenario.input_text(),
            scenario.expected_output,
        )
        assert scenario.expected_output not in golden.input


def test_input_text_and_redactions_carry_the_candidate_content() -> None:
    answered, generated = CASES["TC-01"], CASES["TC-06"]
    assert answered.question is not None and answered.answer is not None
    text = answered.input_text()
    assert answered.question.question in text and answered.answer in text
    assert "Candidate answer" not in generated.input_text()
    assert set(answered.redactions()) == {
        answered.config.job_title,
        *answered.config.skills,
        answered.question.question,
        answered.answer,
    }
