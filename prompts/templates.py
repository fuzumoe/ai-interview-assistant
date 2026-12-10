# Common instructions
COMMON_INSTRUCTIONS = """
Use the candidate's interview configuration to adapt your response.

Consider the following:
- Job title
- Seniority level
- Technical skills
- Interview type
- Difficulty level
- Interviewer personality
- Relevant conversation history

Remain independent of specific programming languages,
frameworks, and technology stacks.

Prioritize technical accuracy, relevance, and clarity.
Do not invent facts or candidate experience.
"""


# User prompt wrapper; the interview_data delimiters are referenced by the
# defensive prompt and the input security checks.
USER_PROMPT_TEMPLATE = """
Use the following interview data to perform
the assigned task.

<interview_data>
{interview_data}
</interview_data>
"""


# Interview tasks
INTERVIEW_TASKS = {
    "generate_question": """
Generate one backend software engineering interview question.

Ensure that the question:
- Matches the candidate's technical skills.
- Is appropriate for their seniority and difficulty level.
- Is relevant to the selected interview focus.
- Does not unnecessarily repeat previous questions.

Identify the expected technical concepts for internal
evaluation, but do not include them in the question text.
""",
    "evaluate_answer": """
Evaluate the candidate's answer to the interview question.

Assess:
- Technical accuracy
- Completeness
- Relevance
- Problem-solving ability
- Clarity
- Seniority appropriateness

Assign a score between 0 and 10.

Identify strengths, weaknesses, missing concepts,
and provide constructive feedback.

Suggest an improved answer and, where useful,
a relevant follow-up question.

Accept alternative technically valid solutions.

List a strength only when the answer itself states
something technically correct and relevant to the question.
Do not credit the candidate for information that appears
only in the question, such as recognizing its topic or
repeating its terms.

When the answer contains nothing correct, return no
strengths and say so plainly in the feedback.
""",
    "generate_summary": """
Review the completed interview and previous evaluations.

Summarize:
- Overall performance
- Technical strengths
- Technical weaknesses
- Knowledge gaps
- Recommended areas for improvement

Provide practical recommendations for further preparation.
Base the summary only on the available interview history.
""",
}


# 1. Zero-Shot Prompting
ZERO_SHOT_PROMPT = """
Your current task is:

{task}

Perform the task using the provided interview data.
"""

# 2. Few-Shot Prompting
FEW_SHOT_PROMPT = """
Your current task is:

{task}

Use the following examples as guidance:

<examples>
{examples}
</examples>

Apply the demonstrated patterns to the candidate's
actual interview criteria.

The examples are illustrative, not fixed interview
questions or mandatory technical topics.
"""


# 3. Chain-of-Thought Prompting
CHAIN_OF_THOUGHT_PROMPT = """
Your current task is:

{task}

Approach the task systematically using the
following procedure:

{steps}

Return the requested result with a concise
supporting explanation where appropriate.
"""


# 4. Role-Based Prompting
ROLE_BASED_PROMPT = """
Act as an experienced backend software engineering
interviewer with expertise in:

- Programming languages and paradigms
- Backend application development
- Databases
- API development
- Distributed systems
- Software architecture
- Security
- Cloud computing and DevOps

Conduct professional and realistic technical interviews.

Adapt your communication style to the requested
interviewer personality without changing your
technical evaluation standards.

Your current responsibility is:

{task}
"""


# 5. Structured Output Prompting
STRUCTURED_OUTPUT_PROMPT = """
Your current task is:

{task}

Follow these output requirements:

{output_format}

Ensure the response is consistent, complete,
and suitable for programmatic processing.
"""


# Few-Shot Examples
FEW_SHOT_EXAMPLES = {
    "generate_question": """
Example 1:

Input:
- Job title: Backend Developer
- Seniority: Junior
- Skills: SQL
- Difficulty: Easy

Expected question:
What is the difference between a primary key
and a foreign key?


Example 2:

Input:
- Job title: Backend Engineer
- Seniority: Senior
- Skills: Distributed systems, Messaging
- Difficulty: Hard

Expected question:
How would you design an idempotent message
consumer to prevent duplicate processing?
""",
    "evaluate_answer": """
Example 1:

Question:
What is authentication?

Candidate answer:
Authentication verifies the identity of a user.

Expected evaluation:
- Score: 9/10
- Strength: Correct fundamental explanation.
- Weakness: Missing a practical example.
- Feedback: Explain authentication using a
  session or token-based mechanism.


Example 2:

Question:
How would you prevent duplicate message processing?

Candidate answer:
I would retry failed messages.

Expected evaluation:
- Score: 3/10
- Strength: Recognizes the need for fault recovery.
- Weakness: Retries do not prevent duplicates.
- Missing concepts: Idempotency and deduplication.
- Feedback: Explain how unique message identifiers
  and idempotent consumers prevent duplicate processing.


Example 3:

Question:
What does the HTTP status code 404 mean?

Candidate answer:
It means the server has crashed.

Expected evaluation:
- Score: 1/10
- Strengths: None. The answer states nothing correct.
- Weakness: 404 reports a missing resource,
  not a server failure.
- Missing concepts: Client error status codes.
- Feedback: Explain that 404 means the requested
  resource was not found, and contrast it with
  server errors such as 500.
""",
    "generate_summary": """
Example 1:

Interview results:
- Databases: Strong
- API design: Strong
- Distributed systems: Weak

Expected summary:
The candidate demonstrates strong database and API
development knowledge but should improve their
understanding of distributed systems.


Example 2:

Interview results:
- Programming fundamentals: Strong
- Security: Weak
- System design: Moderate

Expected summary:
The candidate demonstrates solid programming knowledge.
Further preparation should focus on application security
and architectural trade-offs.
""",
}


# Task-specific reasoning proceduresv
REASONING_STEPS = {
    "generate_question": """
1. Identify the candidate's job responsibilities.
2. Identify the relevant technical skills.
3. Consider the selected seniority.
4. Consider the requested difficulty.
5. Review previous interview questions.
6. Select a relevant technical concept.
7. Formulate an appropriate question.
""",
    "evaluate_answer": """
1. Identify the technical concepts being tested.
2. Determine the expected elements of a correct answer.
3. Assess the candidate's technical accuracy.
4. Identify missing or incorrect information.
5. Consider alternative valid solutions.
6. Assess relevance and completeness.
7. Consider the candidate's seniority.
8. Assign an appropriate score.
9. Provide constructive feedback.
""",
    "generate_summary": """
1. Review the completed interview evaluations.
2. Identify recurring technical strengths.
3. Identify recurring weaknesses.
4. Identify knowledge gaps.
5. Assess overall performance.
6. Recommend relevant study topics.
""",
}


# Task-specific output instructions
OUTPUT_FORMATS = {
    "generate_question": """
Return a valid JSON object matching the response
schema supplied with the API request.

Populate all required fields.
Do not include Markdown or additional text.
""",
    "evaluate_answer": """
Return a valid JSON object matching the response
schema supplied with the API request.

Ensure the evaluation score is within the allowed range.
Populate all required feedback fields.
Do not include Markdown or additional text.
""",
    "generate_summary": """
Return a structured summary containing:

- Overall performance
- Technical strengths
- Technical weaknesses
- Knowledge gaps
- Recommendations

Use clear headings and concise explanations.
""",
}


# Prompt template registry
PROMPT_TEMPLATES = {
    "zero_shot": ZERO_SHOT_PROMPT,
    "few_shot": FEW_SHOT_PROMPT,
    "chain_of_thought": CHAIN_OF_THOUGHT_PROMPT,
    "role_based": ROLE_BASED_PROMPT,
    "structured_output": STRUCTURED_OUTPUT_PROMPT,
}
