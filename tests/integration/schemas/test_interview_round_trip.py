import json

from schemas.interview import InterviewConfig, InterviewFeedback, InterviewQuestion


def test_interview_models_round_trip_through_json(
    interview_config: InterviewConfig,
    interview_question: InterviewQuestion,
) -> None:
    feedback = InterviewFeedback(
        score=8,
        strengths=["Identifies idempotency"],
        weaknesses=["Does not explain key storage"],
        missing_concepts=["Key expiration"],
        feedback="A technically sound answer with one important omission.",
        improved_answer="Use a persisted idempotency key and define its lifetime.",
        follow_up_question="How would you handle retries after key expiration?",
    )
    serialized = json.dumps(
        {
            "config": interview_config.model_dump(mode="json"),
            "question": interview_question.model_dump(mode="json"),
            "feedback": feedback.model_dump(mode="json"),
        }
    )
    payload = json.loads(serialized)

    assert InterviewConfig.model_validate(payload["config"]) == interview_config
    assert InterviewQuestion.model_validate(payload["question"]) == interview_question
    assert InterviewFeedback.model_validate(payload["feedback"]) == feedback
