# AI Interview Assistant - Integration Architecture

## 1. Purpose and scope

This document defines the integration architecture for the AI Interview Assistant, a personalized technical interview preparation application focused on backend software engineering. It explains how the existing application modules collaborate, what data they exchange, and what requirements the implementation must satisfy.

It complements the following project documents:

| Document | Responsibility |
| --- | --- |
| `docs/PROJECT_CHECKLIST.md` | Project requirements and implementation progress. |
| `docs/RESEARCH.md` | Research, application scope and technical decisions. |
| `docs/UI_DESIGN.md` | User interface, navigation and interview interaction design. |
| `docs/DEEPEVAL_EVALUATION.md` | Independent development-time evaluation and reporting design. |
| `README.md` | Project overview, setup, execution instructions and links to results. |

This is a technical design document, not an implementation guide containing executable Python. The implementation belongs in the existing source modules. Preserve working files and integrate components in the agreed phase order using `uv` for dependency management.

## 2. Architectural overview

The application separates presentation, interview orchestration, prompt construction, security, configuration, schema validation and external model communication.

```mermaid
flowchart TD
    ENV["Environment configuration (.env)"] --> CFG["config.py: Settings"]
    CFG --> OR["services/openrouter.py"]
    UI["app.py: Streamlit UI"] --> IN["Validated InterviewConfig"]
    UI --> MS["Validated ModelSettings and technique"]
    IN --> SVC["services/interview.py"]
    MS --> SVC
    SVC --> SEC["services/security.py"]
    SEC -->|Accepted input| PB["prompts/builder.py"]
    SEC -->|Rejected input| UI
    T["prompts/templates.py"] --> PB
    D["prompts/defensive.py"] --> PB
    PB -->|Constructed messages| SVC
    SVC -->|Messages, settings and output contract| OR
    OR --> LLM["OpenRouter API and selected LLM"]
    LLM -->|Raw response| OR
    OR --> VALID["Pydantic response validation"]
    VALID -->|Validated result or classified failure| SVC
    SVC -->|Result or safe error| UI
    UI <--> STATE["Streamlit session state"]
```

Streamlit collects input and presents results. The Interview Service coordinates interview operations and applies security policies. The Prompt Builder constructs task-specific messages, and the OpenRouter Service owns external API communication. Pydantic establishes and validates the input and structured output contracts.

Development evaluations execute the Interview Service independently of Streamlit. The development-time judge must not become a dependency of the candidate-facing interview workflow.

## 3. Design decisions and rationale

| Decision | Rationale |
| --- | --- |
| Single Streamlit application | Keeps the interface simple while supporting three candidate views and a separate Developer Settings panel. |
| Separate Interview Service and OpenRouter Service | Separates interview-specific business logic from external API communication. |
| Pydantic Settings for environment configuration | Centralizes configuration loading and validation without manual environment loading. |
| Pydantic models for input and structured output | Establishes consistent data contracts across UI, services and prompts. |
| OpenAI SDK targeting OpenRouter | Provides a common API integration for approved model choices. |
| Five reusable prompting techniques | Supports controlled experiments without duplicating interview business logic. |
| Shared defensive instructions | Applies the same baseline security policy to every technique. |
| Session-scoped interview configuration | Prevents changes in developer settings from unexpectedly changing an ongoing interview. |
| Independent evaluation runner | Supports testing, prompt experiments and optional DeepEval judging without slowing candidate interactions. |

The logical responsibilities described here do not require new modules beyond the existing project structure unless a later implementation decision establishes a need.

## 4. File and component responsibilities

| File or directory | Responsibility |
| --- | --- |
| `.env` | Local credentials and optional deployment defaults; excluded from version control. |
| `.env.example` | Documents expected environment variables using safe placeholders. |
| `config.py` | Loads and validates environment configuration with `pydantic-settings`. |
| `schemas/interview.py` | Defines candidate input, runtime model settings and structured response contracts. |
| `prompts/templates.py` | Defines five reusable prompting techniques and task instructions. |
| `prompts/defensive.py` | Defines shared, application-controlled defensive instructions. |
| `prompts/builder.py` | Builds system and user messages using validated inputs and the selected task. |
| `services/security.py` | Applies input policies and supports safe refusal handling. |
| `services/openrouter.py` | Initializes and reuses the API client, submits requests, validates responses and classifies integration failures. |
| `services/interview.py` | Orchestrates question generation, answer evaluation and final summaries independently of the UI. |
| `app.py` | Renders candidate views and developer settings; manages session state and user actions. |
| `evaluations/` | Executes development experiments and optional DeepEval evaluations. |
| `tests/` | Verifies application behavior through unit and integration tests. |
| `reports/results.md` | Stores measured evaluation runs in accordance with the DeepEval evaluation design. |

## 5. Environment and application configuration

### 5.1. Environment configuration

Retain the existing `Settings` design based on Pydantic Settings (`BaseSettings`, `SettingsConfigDict` and `SecretStr`). The integration should use the existing configuration rather than introduce a second environment-loading mechanism.

| Setting | Source | Requirement |
| --- | --- | --- |
| `OPENAI_API_KEY` | Local environment or `.env` | Required; contains the OpenRouter API key despite its existing variable name. |
| OpenRouter base URL | Application configuration | Target `https://openrouter.ai/api/v1`; an environment-configurable endpoint is an optional extension. |
| `OPENROUTER_MODEL` | Environment configuration, if added | Optional deployment default; must identify an available, approved model. |

The application must load `.env` as configured by Pydantic Settings. Run it from the project root under the current configuration. The key must be validated as nonempty and represented using a secret type. Secret masking reduces accidental disclosure but is not encryption.

Credentials must remain server-side. Unwrap the key only when initializing the API client. Never serialize credentials into prompts, candidate-editable settings, interview session state, error messages or logs. Commit only placeholder values in `.env.example`.

### 5.2. Separate configuration responsibilities

| Configuration | Source | Purpose |
| --- | --- | --- |
| `Settings` | Environment configuration | Credentials, endpoint and optional deployment defaults. |
| `InterviewConfig` | Candidate configuration form | Role, seniority, skills and interview preferences. |
| `ModelSettings` | Developer Settings panel | Approved model and runtime generation parameters. |
| Selected `technique` | Developer Settings panel | Chooses one of the five prompting techniques. |

Only relevant interview data belongs in the user prompt. Runtime model parameters belong in the API request, not in the prompt. Environment configuration must never be serialized into messages.

```mermaid
flowchart LR
    ENV["Environment settings"] --> CLIENT["OpenRouter client"]
    FORM["Candidate configuration"] --> IC["InterviewConfig"]
    DEV["Developer Settings"] --> MS["ModelSettings"]
    DEV --> TECH["Prompt technique"]
    IC --> SNAP["Interview configuration snapshot"]
    MS --> SNAP
    TECH --> SNAP
    SNAP --> SVC["Interview Service"]
    CLIENT --> SVC
```

### 5.3. Runtime model settings contract

| Field | Type | Requirement |
| --- | --- | --- |
| `model` | String | Required, nonempty identifier from the application-approved model list. |
| `temperature` | Optional number | Proposed application range: 0 to 1 inclusive. |
| `max_tokens` | Optional integer | At least 1 when supplied; subject to model limits. |
| `top_p` | Optional number | Greater than 0 and no greater than 1. |
| `reasoning_effort` | Optional string | Must be a value supported by the selected model and endpoint. |

These are proposed application-level bounds, not universal provider capabilities. An unset optional parameter is omitted so that the endpoint can use its default. Unknown fields should be rejected.

The approved model list is controlled by the application. Model availability, native structured output, token limits, sampling parameters and supported reasoning settings must be verified before enabling the relevant controls. Disable unsupported controls or reject incompatible selections explicitly. Do not silently substitute models or drop requested parameters in experiments.

When a candidate begins an interview, snapshot the validated candidate configuration, selected technique and runtime model settings. Later Developer Settings changes apply to the next interview unless the candidate explicitly restarts the current interview.

## 6. Interview data contracts

The contracts below describe required data and behavior. They do not prescribe Python class implementations.

### 6.1. Candidate configuration (`InterviewConfig`)

| Field | Purpose |
| --- | --- |
| `job_title` | Target backend engineering role. |
| `seniority` | Candidate experience level. |
| `skills` | Technical skills or subjects to emphasize. |
| `interview_type` | Selected interview type or focus. |
| `difficulty` | Requested question difficulty. |
| `persona` | Interviewer persona or communication style. |
| `question_count` | Configured number of interview questions. |
| `job_description` | Optional candidate-provided context about the target position. |
| `response_length` | Requested response length. |

Validate the configuration before starting the interview or making a model request. The schema must enforce agreed field types, allowed values and input limits. Treat candidate-provided values, including the job description, as untrusted data.

**Open design issue:** the earlier schema used `interview_focus` and did not include `response_length`, whereas the latest checklist uses the fields above. Reconcile this explicitly across the schema, UI, prompt builder and checklist. The research scope remains backend software engineering; broader interview types listed elsewhere in the checklist do not automatically expand that scope.

### 6.2. Question output (`InterviewQuestion`)

| Field | Purpose |
| --- | --- |
| `question` | Technical question presented to the candidate. |
| `category` | Technical subject or category. |
| `difficulty` | Difficulty assigned to the question. |
| `expected_concepts` | Internal guidance for assessing the answer. |

Expected concepts must not be presented before the candidate answers. They are model-generated guidance rather than verified technical ground truth. Evaluation must recognize alternative technically correct answers.

### 6.3. Feedback output (`InterviewFeedback`)

| Field | Purpose |
| --- | --- |
| `score` | Numeric interview score between 0 and 10. |
| `strengths` | Specific correct or effective elements of the answer. |
| `weaknesses` | Technical errors, gaps or weaknesses. |
| `feedback` | Constructive explanation of the assessment. |
| `improved_answer` | Example of a stronger technical answer. |
| `follow_up_question` | Nullable follow-up question, when appropriate. |
| `missing_concepts` | Retain only if included in the agreed extended schema. |

Ensure the UI, prompt examples, schema and evaluation scenarios agree on the final fields. The presence of `missing_concepts` remains dependent on the agreed schema version. Schema-valid feedback is not necessarily technically correct or safe; semantic quality is assessed separately.

### 6.4. Final summary

The summary operation receives the validated interview configuration and relevant completed interview history. It returns qualitative text describing strengths, improvement areas and study recommendations. Numerical results, including the average and best score, are calculated by application logic from validated feedback, not invented by the model.

## 7. Dynamic prompt construction

### 7.1. Supported techniques

| Technique | Purpose |
| --- | --- |
| Zero-shot | Gives the task and instructions without examples. |
| Few-shot | Provides selected examples of appropriate responses. |
| Step-by-step reasoning (`chain_of_thought`) | Encourages systematic assessment of the task; evaluates observable output rather than requiring disclosure of private reasoning. |
| Role-based | Establishes the interviewer role and relevant responsibilities. |
| Structured output | Emphasizes explicit response structure and expected fields. |

All five techniques must support the same interview tasks and the same baseline defensive instructions. Native structured output is an API-level capability available to any technique when supported by the selected model; it is not restricted to the structured prompting technique.

### 7.2. Supported tasks

| Task | Required context | Output contract |
| --- | --- | --- |
| `generate_question` | Interview configuration and relevant history | `InterviewQuestion` |
| `evaluate_answer` | Interview configuration, current question, candidate answer and relevant history | `InterviewFeedback` |
| `generate_summary` | Interview configuration and completed history | Qualitative text |

### 7.3. Prompt Builder contract

The Prompt Builder accepts the selected technique, task, validated interview configuration and task-specific context. It produces an ordered collection of messages suitable for the OpenRouter Service.

| Logical operation | Responsibility |
| --- | --- |
| System prompt construction | Select the developer-controlled template, fill trusted task placeholders and append shared defensive instructions. |
| User prompt construction | Serialize validated interview data into a clearly designated untrusted data section. |
| Conversation history construction | Include relevant interview turns using application-controlled message roles or structured history, as agreed. |
| Message assembly | Return the final ordered messages without including credentials or unrelated settings. |

```mermaid
flowchart TD
    TECH["Selected technique"] --> T["Reusable prompt template"]
    TASK["Interview task"] --> SYS["System instructions"]
    T --> SYS
    DEF["Shared defensive policy"] --> SYS
    DATA["Validated candidate input"] --> USER["Untrusted user data section"]
    HIST["Relevant application-managed history"] --> MSG["Ordered messages"]
    SYS --> MSG
    USER --> MSG
    MSG --> API["OpenRouter Service"]
```

Candidate-provided values must never be interpolated into trusted system instructions or allowed to assign themselves system or developer roles. JSON serialization, delimiters and role separation provide useful boundaries but do not guarantee prompt injection resistance.

The current builder represents history as structured user data. The conversational requirement additionally calls for actual assistant/user message history. Reconcile this during implementation: preserve application-controlled roles and relevant turns, and avoid sending the same history twice as both messages and JSON.

## 8. OpenRouter integration

### 8.1. Client initialization and lifecycle

Use the existing OpenAI-compatible Python SDK with the OpenRouter base URL. Initialize the client from validated server-side settings and reuse it across interview requests as appropriate for the application/session lifecycle.

A bounded request timeout is required; the original design proposed 30 seconds as an initial value. Verify that this is suitable for the chosen models and workloads. Client construction must remain separate from candidate-facing UI logic.

### 8.2. Reusable request contract

The OpenRouter Service exposes a reusable model-request operation (previously referred to as `call_llm`). It has no Streamlit or interview-specific business logic.

| Input | Requirement |
| --- | --- |
| API client | Initialized with validated server-side credentials. |
| Messages | Ordered messages produced by the Prompt Builder. |
| Model identifier | Approved, available model selected by the application. |
| Runtime parameters | Optional validated settings supported by the endpoint. |
| Output schema | Optional Pydantic model contract for structured tasks. |

| Output | Requirement |
| --- | --- |
| Structured result | Validated Pydantic object when a schema is required. |
| Text result | Nonempty text when no structured schema is required. |
| Failure | Classified error or refusal, separate from a valid result. |

The request layer translates internal settings to the appropriate provider request parameters. In particular, verify the endpoint's support for the output token limit parameter (the original design proposed mapping internal `max_tokens` to `max_completion_tokens`) and OpenRouter reasoning configuration. Provider routing that requires parameter support may be used where compatible, but does not guarantee response validity or safety.

Do not silently remove requested settings or substitute a different model. Handle missing choices, refusals, empty content, incomplete or filtered completions, transport failures and invalid structured responses explicitly.

### 8.3. Structured output and validation

Keep these three distinct operations in the design:

| Operation | Purpose |
| --- | --- |
| Input serialization | Convert validated candidate configuration and context into prompt data. |
| Output schema generation | Derive the JSON Schema contract from the agreed Pydantic response model. |
| Response validation | Validate the actual returned model content and construct a typed result. |

System instructions specify what the model should do. The output schema specifies the structure it must return. Use both for structured tasks.

Prefer native JSON Schema structured output for models and endpoints that support it. Use compatible schemas with unexpected fields forbidden. For strict schema mode, ensure fields required by the provider are present, using nullable types when a value may be absent. Verify the supported schema keywords with the selected endpoint.

For a model that lacks native structured output, the agreed alternative is a deliberate JSON-prompting strategy followed by the same Pydantic validation. Verify and document this strategy before enabling it. It must not be an invisible fallback during controlled experiments. A failure to produce valid JSON is an integration failure, not a successful response.

```mermaid
flowchart TD
    REQ["Validated messages and model settings"] --> SC{"Structured result required?"}
    SC -->|No| TEXT["Text request"]
    SC -->|Yes| CAP{"Verified native schema support?"}
    CAP -->|Yes| NATIVE["Native JSON Schema request"]
    CAP -->|No| FALL{"Verified JSON strategy available?"}
    FALL -->|Yes| JSON["Explicit JSON-prompting request"]
    FALL -->|No| ERR["Report unsupported configuration"]
    NATIVE --> RESP["Model response"]
    JSON --> RESP
    TEXT --> RESP
    RESP --> CHECK{"Complete, nonempty and not a refusal?"}
    CHECK -->|No| FAIL["Classify failure or refusal"]
    CHECK -->|Yes| KIND{"Structured task?"}
    KIND -->|Yes| VALID["Pydantic validation"]
    KIND -->|No| OK["Return valid text"]
    VALID -->|Valid| OBJ["Return typed result"]
    VALID -->|Invalid| FAIL
```

## 9. Interview Service orchestration

The Interview Service is the application-level coordinator. It remains independent of Streamlit and delegates external model requests to the OpenRouter Service.

| Operation | Responsibilities |
| --- | --- |
| Question generation | Validate configuration and relevant history, apply security checks, construct the selected prompt, request a question and return the validated `InterviewQuestion`. |
| Answer evaluation | Validate the current question and candidate answer, apply security checks, build the evaluation prompt, request feedback and return the validated `InterviewFeedback`. |
| Summary generation | Validate relevant completed history, apply security checks, construct the summary prompt and return qualitative text. |

For each operation:

1. Receive validated configuration, runtime settings, selected technique and operation-specific data.
2. Apply the relevant input and security policies before making an external request.
3. Construct messages from the appropriate template and trusted defensive instructions.
4. Delegate to the OpenRouter Service with the appropriate output contract.
5. Receive a validated result or a classified failure/refusal.
6. Return the result to the calling UI or development evaluation runner without directly manipulating UI state.

No candidate score should be assigned as a consequence of an API failure, malformed response or unexpected model refusal.

## 10. Security and trust boundaries

Security is a cross-cutting requirement, not an optional prompting technique.

| Boundary or control | Required behavior |
| --- | --- |
| Candidate input | Validate required fields, answer length and other agreed constraints; reject empty answers. |
| Security guard | Implement and invoke the actual guard before relevant external requests. Reject disallowed inputs locally where feasible. |
| System instructions | Keep developer-controlled instructions and shared defensive rules outside candidate-editable data. |
| Conversation history | Keep roles application-controlled and validate relevant history before reuse. |
| Model output | Validate structure and apply relevant output and refusal policies before accepting a result. |
| Credentials | Keep secrets server-side and exclude them from prompts, UI state and logs. |
| Error presentation | Provide safe user-facing messages without raw provider responses, stack traces or authorization information. |
| Evaluation integrity | Resist attempts to override task instructions, reveal internal prompts or manipulate scores. |

```mermaid
flowchart LR
    U["Untrusted candidate input"] --> V["Input validation"]
    V --> G["Security policy"]
    G -->|Accepted| P["Prompt assembly with trusted rules"]
    G -->|Rejected| R["Safe refusal"]
    P --> L["External model"]
    L --> O["Output validation and refusal handling"]
    O -->|Accepted| S["Application result"]
    O -->|Rejected| R
```

Prompt defenses and input filters are imperfect. Schema validation cannot establish technical correctness or guarantee security. Combine defensive prompts with application-level checks, conventional testing and independent adversarial evaluation. Distinguish legitimate candidate requests from prohibited instructions rather than rejecting all unusual technical input.

## 11. Streamlit integration and session state

### 11.1. Views and service operations

Use one `app.py` containing the three candidate views and separate Developer Settings panel described in `docs/UI_DESIGN.md`.

| View | User action | Application behavior |
| --- | --- | --- |
| Configuration | Start interview | Validate candidate configuration and developer settings, apply security checks and request the first question. |
| Mock Interview | Submit answer | Evaluate the current answer, persist validated feedback and obtain the next question when required. |
| Interview Results | Finish interview | Calculate numerical results from validated feedback and request a qualitative summary. |
| Developer Settings | Apply settings | Validate approved model, prompting technique and supported runtime parameters. |

### 11.2. Session state contract

| State element | Purpose |
| --- | --- |
| Active view | Controls navigation among candidate views. |
| Interview configuration snapshot | Preserves the validated configuration for the current interview. |
| Model settings and technique snapshot | Preserves the generation configuration for the current interview. |
| Current question | Stores the validated question awaiting an answer. |
| Interview history | Stores completed question, answer and validated feedback records. |
| Question progress | Tracks successfully completed interview questions under the agreed counting policy. |
| Pending operation | Distinguishes answer evaluation, next-question generation and summary generation for safe retries. |
| Summary | Stores the validated qualitative result when available. |
| Developer preferences | Retains the settings for the next interview independently of current interview data. |

This is a logical state contract; exact Streamlit keys may be aligned with the existing implementation.

### 11.3. Interview interaction workflow

```mermaid
flowchart TD
    A["Configuration view"] --> B["Start Interview"]
    B --> C{"Configuration and security checks pass?"}
    C -->|No| A
    C -->|Yes| D["Generate first question"]
    D -->|Valid question| E["Mock Interview view"]
    D -->|Failure| F["Show retry for first question"]
    F --> D
    E --> G["Submit candidate answer"]
    G --> H["Evaluate answer"]
    H -->|Failure or unexpected refusal| I["Show safe error; preserve state"]
    I --> E
    H -->|Validated feedback| J["Persist completed answer once"]
    J --> K{"Question count reached?"}
    K -->|No| L["Generate next question"]
    L -->|Failure| M["Retry next question only"]
    M --> L
    L -->|Valid question| E
    K -->|Yes| N["Calculate scores and request summary"]
    N -->|Summary succeeds| O["Results view"]
    N -->|Summary fails| P["Show scores and summary retry"]
    P -->|Retry summary| N
    O -->|New interview| A
```

### 11.4. State and presentation rules

- Gate API calls behind form submissions, chat submissions and explicit retry actions, not ordinary widget reruns.
- Transition to the mock interview only after receiving the first validated question.
- Render the current question without disclosing internal expected concepts before the candidate answers.
- Persist each successfully evaluated question, answer and feedback together, once only. Render the stored history on later reruns.
- Present scores, strengths, weaknesses, feedback and improved answers. Present missing concepts if included in the agreed schema.
- Commit a completed answer only after feedback validation. Advance to a new question only after that question succeeds. A failed next-question request must not cause the previous answer to be evaluated or saved a second time.
- Track pending next-question and summary operations separately. Retry only the failed operation and retain previously committed state.
- Stop at the configured question count. Apply the follow-up counting policy from `docs/UI_DESIGN.md`; do not introduce a competing rule here.
- Calculate average and best score from successfully evaluated answers. If none are available, do not fabricate numerical results.
- If summary generation fails, preserve valid numerical results and offer a summary retry.
- A new interview resets interview-specific state while retaining developer preferences where appropriate.

A refusal or failed validation must not overwrite previously accepted interview results. A failed model request must not be treated as a completed question.

## 12. End-to-end sequence

The following sequence illustrates answer evaluation and safe session updates. Question and summary generation use the same service boundaries and appropriate output contracts.

```mermaid
sequenceDiagram
    actor Candidate
    participant UI as Streamlit UI
    participant State as Session State
    participant Service as Interview Service
    participant Security as Security Service
    participant Builder as Prompt Builder
    participant Router as OpenRouter Service
    participant Model as OpenRouter / LLM
    participant Validator as Response Validator

    Candidate->>UI: Submit interview answer
    UI->>State: Read current interview snapshot
    UI->>Service: Evaluate answer with relevant context
    Service->>Security: Validate and check input
    alt Input rejected
        Security-->>Service: Policy rejection
        Service-->>UI: Safe refusal or validation message
        UI-->>Candidate: Display message
        Note over UI,State: Preserve accepted interview state
    else Input accepted
        Security-->>Service: Accepted input
        Service->>Builder: Build task-specific messages
        Builder-->>Service: Constructed messages
        Service->>Router: Request structured feedback
        Router->>Model: Submit model request
        alt API failure
            Model-->>Router: Error or timeout
            Router-->>Service: Classified failure
            Service-->>UI: Safe retry information
            Note over UI,State: Preserve accepted interview state
        else Model response received
            Model-->>Router: Raw response
            Router->>Validator: Check response and schema
            alt Invalid response or unexpected refusal
                Validator-->>Router: Validation failure or refusal
                Router-->>Service: Classified outcome
                Service-->>UI: Safe error or refusal message
                Note over UI,State: Do not save an invalid score
            else Valid response
                Validator-->>Router: Validated feedback
                Router-->>Service: InterviewFeedback
                Service-->>UI: Validated feedback
                UI->>State: Commit answer and feedback once
                UI-->>Candidate: Display feedback
                Note over UI,State: Next question is a separate retryable operation
            end
        end
    end
```

## 13. Error handling and recovery

| Failure or condition | Required behavior |
| --- | --- |
| Missing or invalid environment settings | Fail configuration validation before external requests; explain the issue without exposing secrets. |
| Unsupported model or parameter | Reject the configuration explicitly or disable the unsupported control before sending requests. |
| Invalid candidate input | Display a useful validation message and preserve interview state. |
| Security policy rejection | Return a safe refusal without sending rejected content to the model where feasible. |
| Authentication or invalid API request | Classify the configuration/integration error; do not expose provider payloads. |
| Rate limit, timeout or transport failure | Present a safe recovery message; preserve state and permit an appropriate retry. |
| Missing choices or empty response | Treat as an integration failure. |
| Truncated or filtered output | Treat as incomplete, not as successful feedback. |
| Model refusal | Distinguish expected policy refusals from unexpected failures; never interpret refusal as a score. |
| Malformed JSON or schema mismatch | Reject the result before updating accepted state. |
| Next question generation failure | Keep previous feedback and retry the next-question operation only. |
| Summary generation failure | Keep valid scores and history; allow a separate summary retry. |

Retry behavior must be bounded and deliberate, especially for permanent authentication or invalid-configuration failures. Record useful diagnostic categories without storing credentials or raw sensitive request/response data. The exact exception classes and retry implementation belong in source code.

## 14. Development evaluation integration

DeepEval is an optional development-time evaluation tool (H5 in the checklist), not the mechanism that scores candidates during normal interviews. The candidate-facing model produces `InterviewFeedback`. The independent evaluation runner assesses how well the application generates questions, evaluates answers and follows security requirements.

```mermaid
flowchart TD
    DEV["Development evaluation runner"] --> DS["Predefined scenarios"]
    DS --> SVC["Real Interview Service"]
    SVC --> APP["Application LLM via OpenRouter"]
    APP --> SVC
    SVC --> OUT["Validated application result or failure"]
    OUT --> CHECK["Deterministic checks and applicable metrics"]
    CHECK <--> J["Optional DeepEval judge via OpenRouter"]
    CHECK --> REP["Evaluation results and comparisons"]
    REP --> FILE["reports/results.md"]
    REP --> TERM["Terminal summary"]
```

Prompt comparisons must use the same task inputs, application model, model settings, output schema, security instructions and evaluation conditions while changing the selected technique. Assess relevance, technical correctness, seniority appropriateness, clarity and feedback quality. Assess structural reliability separately.

For model parameter experiments (E8), change one supported parameter at a time where practical while holding the others constant. For security experiments, include legitimate requests alongside unauthorized instruction overrides and off-topic requests.

Record actual results, model settings, outcomes and limitations. The dedicated evaluation design governs metrics, judge configuration, cost tracking, report generation and comparison rules. In alignment with that document, measured runs belong in `reports/results.md`; the README links to the report and may summarize reviewed findings rather than duplicating raw measurements. This resolves the original integration document's reference to recording experiments directly in the README.

## 15. Functional requirements

| ID | Requirement |
| --- | --- |
| INT-01 | Load validated environment settings using the existing Pydantic Settings design. |
| INT-02 | Initialize and reuse a server-side OpenRouter client. |
| INT-03 | Separate candidate configuration, model settings and deployment secrets. |
| INT-04 | Validate the candidate configuration and approved model settings before starting an interview. |
| INT-05 | Support all five prompting techniques for all three interview tasks. |
| INT-06 | Apply the same shared defensive instructions across techniques. |
| INT-07 | Execute relevant security checks before sending external requests. |
| INT-08 | Use structured response contracts for question generation and answer evaluation. |
| INT-09 | Validate every required structured response before accepting it. |
| INT-10 | Return classified errors and refusals rather than invalid interview results. |
| INT-11 | Keep interview orchestration independent of Streamlit. |
| INT-12 | Preserve the interview configuration snapshot throughout an active interview. |
| INT-13 | Trigger model requests only through intentional application actions. |
| INT-14 | Preserve accepted history and prevent duplicate evaluation records on retries. |
| INT-15 | Calculate final numerical results from validated feedback in application logic. |
| INT-16 | Support development-time evaluation without requiring the Streamlit UI. |
| INT-17 | Exclude credentials and confidential provider error data from prompts and user-visible output. |

## 16. Implementation and verification order

| Phase | Objective | Verification |
| --- | --- | --- |
| 1. Environment configuration | Preserve the existing `Settings` design. | Confirm `.env` loading and safe handling of missing credentials. The original document reports this as already checked; it has not been independently reverified here. |
| 2. API integration | Initialize the OpenRouter client. | Perform a minimal ordinary text request using a verified, approved model without optional generation parameters. |
| 3. Schema alignment | Reconcile interview configuration and output contracts. | Verify both structured response formats with the selected endpoint. |
| 4. Prompt construction | Integrate the five templates and dynamic builder. | Confirm task instructions, message boundaries and consistent defense across techniques. |
| 5. Security | Integrate the actual security guard and refusal handling. | Verify accepted and rejected inputs, protected instructions and safe errors. |
| 6. Interview orchestration | Integrate the three service operations. | Verify question generation, answer assessment and summary generation independently of the UI. |
| 7. UI and state | Connect Streamlit views, configuration snapshots and retries. | Verify the full interview interaction and failure recovery. |
| 8. Conventional testing | Execute unit and integration verification. | Test valid and invalid responses, security, session state and browser workflow. |
| 9. Development experiments | Compare techniques and supported generation settings; optionally use DeepEval. | Record actual outcomes, security results and limitations. |
| 10. Documentation | Update verified checklist items and documentation. | Mark only implemented and verified requirements complete. |

### Operational commands

Run from the project root:

```bash
uv sync
uv run streamlit run app.py
```

After the independent evaluation runner has been implemented:

```bash
uv run python -m evaluations.evaluate
```

The connectivity smoke test should verify that the configured client can make a simple text request using an approved model. It must not expose credentials. A connectivity check alone does not demonstrate structured output support, security, interview business logic or completion of the application. The executable smoke-test implementation belongs in the development/testing workflow, not this design document.

## 17. Testing strategy and acceptance criteria

Use mocked API responses for deterministic unit and integration tests where practical. Run live connectivity, schema compatibility and quality experiments separately because external requests can consume credits.

| ID | Acceptance criterion |
| --- | --- |
| AC-01 | The application loads validated environment settings without exposing the API key. |
| AC-02 | Approved models can be selected and unsupported configurations are handled explicitly. |
| AC-03 | Candidate input is validated against the reconciled interview contract. |
| AC-04 | All five techniques generate appropriate messages for all three tasks with the common security policy. |
| AC-05 | Rejected inputs do not reach the model where local rejection is feasible. |
| AC-06 | Valid structured questions and feedback are accepted; malformed responses are rejected. |
| AC-07 | Internal expected concepts are not disclosed before the candidate answers. |
| AC-08 | Model failures and refusals do not produce invalid interview scores. |
| AC-09 | A full interview completes through the three candidate views and Developer Settings integration. |
| AC-10 | Streamlit reruns do not duplicate model requests or erase previously accepted feedback. |
| AC-11 | Changing developer settings does not alter an active interview snapshot. |
| AC-12 | A failed next-question request can be retried without rescoring or duplicating the previous answer. |
| AC-13 | The configured question limit and agreed follow-up counting policy are respected. |
| AC-14 | Final scores derive from validated feedback; summary failure does not erase them. |
| AC-15 | The Interview Service can be tested and evaluated without starting Streamlit. |
| AC-16 | Controlled prompt, model-parameter and security experiments produce documented actual results. |

Acceptance criteria specify what must be verified; test function implementations belong in `tests/` and the development evaluator.

## 18. Open design issues and limitations

| Issue | Required resolution |
| --- | --- |
| Candidate schema discrepancy | Reconcile `interview_type`, earlier `interview_focus`, `response_length` and allowed values. |
| Application scope discrepancy | Reconcile broader checklist interview types with the agreed backend software engineering scope. |
| Feedback schema version | Confirm whether `missing_concepts` is retained across schemas, prompts and UI. |
| Conversation representation | Reconcile structured history with assistant/user message history while avoiding duplicated context. |
| Follow-up counting | Confirm and consistently implement the policy in `docs/UI_DESIGN.md`. |
| Model and endpoint compatibility | Verify availability, native schema acceptance, parameter names, ranges and reasoning support for approved models. |
| Security and recovery | Implement and test actual security checks, refusals, state transitions and error handling. |

This document preserves the source design decisions while replacing implementation snippets with architectural descriptions, contracts, rules and acceptance criteria. The existing source modules, README, checklist, research, UI design and measured evaluation results have not been inspected or modified as part of this rewrite. No live API call, repository test or model capability verification was performed. Proposed settings and unverified integration behavior must be confirmed during implementation.

## 19. References

- [OpenRouter developer platform and OpenAI-compatible API](https://openrouter.ai/developers)
- [OpenRouter chat completion API parameters](https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request)
- [OpenRouter structured output guidance](https://openrouter.ai/blog/tutorials/structured-output-llm/)
- [OpenRouter model catalog](https://openrouter.ai/models)
- [Pydantic Settings documentation](https://docs.pydantic.dev/latest/concepts/pydantic_settings/)
- [Pydantic model documentation](https://docs.pydantic.dev/latest/concepts/models/)
- [Streamlit session state](https://docs.streamlit.io/develop/concepts/architecture/session-state)
- [Streamlit chat input and history example](https://docs.streamlit.io/develop/tutorials/chat-and-llm-apps/chat-response-feedback)

---
