# QueryKart AI — System Architecture

**Design and implementation notes · Local live prototype and hosted offline demo · 31 December 2026**

[Back to README](../README.md) · [Public demo](https://querykart-ai.streamlit.app)

## 1. Purpose and boundaries

QueryKart AI is a conversational natural-language-to-SQL application for a local MySQL database containing Olist e-commerce data. The system translates questions into SQL using Gemini, augments prompts with business definitions and optional examples, applies a read-only security policy, executes approved queries, and returns tabular/visual results.

The design deliberately separates generation, validation, execution, retrieval, conversation state and evaluation. It prioritizes auditable analytical logic, constrained database access and reproducible experiments over autonomous agents or unlimited query retries.

**Implementation snapshot:** public deployment changes at `ac857ba`, merged into `main` through PR #4; baseline checkpoint `baseline_v3` at 47/50 completed questions. The developer demonstrated the hosted offline application on 29 December 2026. Live Gemini/MySQL/RAG execution remains local. Architectural hardening proposals for live hosting are future work.

### Functional requirements

| ID | Requirement | Current state |
| --- | --- | --- |
| F1 | Translate analytical questions into MySQL SELECT queries. | Implemented; partial live benchmark |
| F2 | Ground queries in the schema and documented business rules. | Implemented |
| F3 | Retrieve relevant reference SQL patterns when RAG is enabled. | Implemented; local retrieval tested |
| F4 | Interpret follow-up questions without a separate model-rewriting call. | Implemented; two initial live follow-ups reviewed |
| F5 | Reject unsafe SQL before database execution. | Implemented; unit-tested; live security benchmark pending |
| F6 | Render results, SQL, CSV and charts in a chat interface. | Implemented; local app working |
| F7 | Track quota, failures, latency and tokens. | Implemented; local/session-level tracking |
| F8 | Evaluate stateless SQL accuracy against reference queries. | Implemented; comparison incomplete |
| F9 | Offer a hosted demonstration with no live execution. | Deployed; developer exercised synthetic examples |
| F10 | Automatically validate code changes. | Four GitHub Actions workflows configured; comparison CI pending remote verification |

Non-functional goals are low operational complexity, bounded prompt context, explicit failures instead of silent retries, reproducibility and least-privilege database access. Production availability, multi-tenant isolation and service-level objectives have not been established.

## 2. System context and deployment boundary

```mermaid
flowchart LR
    User[Business user / browser] --> UI
    Dev[Developer / CLI] --> Eval
    subgraph Local[Local Python application and data services]
        UI[Streamlit UI]
        Svc[Chat service]
        Mem[(Session memory)]
        Gen[SQL generator and prompt builder]
        RAG[Local RAG pipeline]
        Chroma[(Persistent ChromaDB)]
        Know[Schema metadata and business knowledge]
        Quota[(Configurable SQLite quota ledger)]
        Gate[SQL validator]
        Exec[SQL executor]
        DB[(Local MySQL: Olist)]
        Eval[Benchmark runner]
        Reports[(Local checkpoints and reports)]
        Demo[Synthetic demo fixtures]
        UI --> Svc
        UI <--> Demo
        Svc <--> Mem
        Svc --> Gen
        Eval --> Gen
        Gen <--> RAG
        RAG <--> Chroma
        Know --> Gen
        DB -->|Schema metadata| Know
        Gen --> Quota
        Svc --> Gate
        Eval --> Gate
        Gate -->|Approved candidate SQL| Exec
        Exec <--> DB
        Exec --> Svc
        Exec --> Eval
        Eval --> Reports
    end
    Quota -->|Reservation outcome| Gen
    Gen -->|After reservation| Gemini[External Gemini API]
    Gemini -->|Candidate SQL and usage metadata| Gen
    Gen --> Svc
    Gen --> Eval
    Svc -->|Results and diagnostics| UI
```

The diagram is a logical component view. SQLite authorizes a request reservation; the Python generator (not SQLite itself) makes the external API call. MySQL schema inspection and reference-query execution are distinct trusted operations, whereas generated SQL must pass the validator before execution. Offline demo mode bypasses the live path.

### Public cloud deployment boundary

```mermaid
flowchart LR
    Visitor[Public browser] <--> Host[Streamlit Community Cloud]
    subgraph Public[Restricted demo process]
        Entry[cloud/streamlit_app.py] --> UI[render_app public demo only]
        UI <--> Fixture[Predefined synthetic fixtures]
        UI <--> Memory[(Session memory)]
        UI --> Results[Tables charts CSV sample SQL]
    end
    Host --> Entry
    Git[GitHub main] --> Host
```

The public entrypoint inserts the repository root on the Python import path and calls the shared `render_app(public_demo_only=True)`. The shared renderer computes live eligibility using the public-mode flag and the local mode selection; public mode forces offline execution and sets RAG false. Live-service imports are deferred until a permitted live request. Even stale session settings cannot activate the public live branch, as covered by a deployment test. No database credentials or Gemini secrets are needed. The public app does not perform SQL validation or execution on sample SQL; it presents known fixtures for demonstration. Session memory is isolated to the current Streamlit session. This is not a comprehensive hosting security audit.

### Trust boundaries and data movement

| Boundary | Data transmitted | Restrictions |
| --- | --- | --- |
| Browser → Streamlit | User question, settings and UI events | Session scoped; no production authentication implemented. Public demo text reaches the hosting process but not Gemini/MySQL. |
| Application → Gemini | Question, schema metadata, business dictionary, optional prior question/SQL context and retrieved examples | No direct MySQL access or credential transfer; result rows are not deliberately included in prompts. |
| Application → MySQL | Schema inspection, trusted benchmark reference SQL, and approved candidate SQL | Dedicated read-only user; candidate queries subject to local policy. |
| Application → local embeddings/ChromaDB | Retrieval question text, vectors, curated example metadata and SQL | Local inference after model availability; first model download may need Hugging Face access. |
| Application → local disk | Vector index, quota reservations, benchmark outputs, environment configuration | Do not publish credentials, raw result artifacts or private state. |

The external model necessarily sees prompt text. A user could include personal data or secrets in a question, and prior SQL can contain literal values; excluding result rows is therefore not equivalent to full PII protection. A production implementation needs a data-classification/redaction policy and access controls.

## 3. Component responsibilities

| Component | Source | Responsibility / interface |
| --- | --- | --- |
| UI | `app.py` | Shared `render_app(public_demo_only=False)`; local mode selection, memory/RAG controls, session events, progress and presentation. |
| Public entrypoint | `cloud/streamlit_app.py` | Imports shared UI and calls `render_app(public_demo_only=True)`; no visitor-controlled live mode. |
| Cloud dependencies | `cloud/requirements.txt` | Streamlit 1.65.0, pandas 2.3.3, NumPy 2.2.6. |
| UI helpers | `ui_helpers.py` | DataFrame normalization, duplicate labels, chart-only Decimal conversion, CSV protection, session metrics and synthetic demo. |
| Orchestration | `services/chat_service.py` | `process_question(...)` coordinates context, generation, validation and execution; returns a structured result. |
| Session memory | `conversation/memory.py` | Bounded successful-turn history; add, read, clear, latest turn. |
| Conversation context | `conversation/context_builder.py` | Serialize recent complete question/SQL pairs into bounded JSON for the model. |
| Prompt builder | `llm/prompts.py` | Combine physical schema, dictionary, restrictions, reference examples, history and current question. |
| SQL generator | `llm/sql_generator.py` | Optional RAG, context-aware retrieval query, quota reservation, Gemini request, SQL cleanup and token/time metadata. |
| Quota guard | `llm/rate_limiter.py` | SQLite-backed attempt reservation and minimum spacing; configurable standalone or shared ledger. |
| Embedding model | `rag/embeddings.py` | Lazily load/cache local MiniLM; produce normalized 384-dimensional vectors. |
| Vector store | `rag/vector_store.py` | Persistent ChromaDB collection with cosine similarity. |
| Ingestion | `rag/ingest.py` | Load curated JSON, embed questions, upsert vectors and metadata. |
| Retrieval | `rag/retriever.py` | Return top-ranked examples and cosine-derived similarity scores. |
| RAG context | `rag/context_builder.py` | Filter and pack complete retrieved examples under a character budget. |
| SQL validation | `security/sql_validator.py` | Parse and check candidate SQL with SQLGlot; deny prohibited operations/relations. |
| Database access | `database/connection.py`, `schema.py`, `executor.py` | Configure connection, inspect authorized schema, execute queries, produce result frames/row counts and timing. |
| Evaluation | `evaluation/run_evaluation.py`, `evaluator.py`, `metrics.py` | Select questions, execute trusted references, compare candidate outcomes, calculate metrics, checkpoint and resume. |
| Offline comparison | `evaluation/compare_runs.py`, `comparison_metrics.py` | Read checkpoints, validate identity and manifests, compute matched statistics and export reports without live services. |

In the stabilized chatbot, `generate_sql(user_question, return_metadata=False, *, use_rag=False, conversation_context="", progress=None)` returns either SQL text or a metadata dictionary. The original baseline version intentionally has a narrower interface and uses its original prompt and transport settings.

## 4. Live request sequence

```mermaid
sequenceDiagram
    actor U as User
    participant UI as Streamlit
    participant S as Chat service
    participant M as Session memory
    participant G as SQL generator
    participant R as Local RAG
    participant P as Prompt builder
    participant Q as SQLite quota guard
    participant L as Gemini API
    participant V as SQL validator
    participant D as MySQL executor
    U->>UI: Submit question with live consent
    UI->>S: process_question(question, memory, settings)
    opt Memory enabled
        S->>M: Read recent successful turns
        M-->>S: Bounded history input
    end
    S->>G: Generate SQL and metadata
    opt RAG enabled
        G->>R: Embed current or enriched follow-up question
        R-->>G: Filtered reference examples
    end
    G->>P: Build schema + rules + context + question
    P-->>G: Prompt
    G->>Q: Reserve one attempt
    alt Local quota available
        Q-->>G: Reservation granted
        G->>L: One generate_content call
        alt API responds successfully
            L-->>G: SQL text or refusal + usage
            G-->>S: Candidate and metadata
            alt UNSUPPORTED_QUESTION
                S-->>UI: Unsupported response, no execution
            else Candidate SQL
                S->>V: Validate candidate
                alt Valid SQL
                    S->>D: Execute approved query
                    alt Execution succeeds
                        D-->>S: DataFrame, row count, timing, truncation
                        opt Memory enabled
                            S->>M: Save successful question and original SQL
                        end
                        S-->>UI: SUCCESS with result and diagnostics
                    else Execution fails
                        D-->>S: Execution error
                        S-->>UI: Failure, preserve memory
                    end
                else Invalid SQL
                    V-->>S: Rejected
                    S-->>UI: Validation error, no execution
                end
            end
        else API failure or timeout
            L-->>G: Exception / HTTP error
            G-->>S: Classified failure
            S-->>UI: Error and live-request pause
        end
    else Quota exhausted
        Q-->>G: LocalQuotaExceeded
        G-->>S: RATE_LIMIT
        S-->>UI: Quota message and live-request pause
    end
```

RAG preparation errors occur before quota reservation and terminate generation without sending a Gemini request. UI progress callbacks expose prompt preparation, quota waiting, API waiting, response processing, SQL validation and execution. The busy flag and explicit live-consent gate reduce accidental submissions; they are session-local safeguards, not a distributed idempotency mechanism.

The HTTP timeout applies to the transport, not the entire request. Model loading, schema reads, the minimum quota interval and MySQL execution all contribute to end-to-end latency.

## 5. Data model and business semantics

The allowed analytical database is `olist`. The following join graph is a simplified representation of the tables used in the project, not a complete physical DDL specification.

```mermaid
flowchart TB
    C[customers<br/>customer_id<br/>customer_unique_id<br/>customer_state] ---|customer_id| O[orders<br/>order_id<br/>customer_id<br/>order_status<br/>order_purchase_timestamp]
    O ---|order_id| I[order_items<br/>order_id<br/>order_item_id<br/>seller_id<br/>price<br/>freight_value]
    O ---|order_id| P[order_payments<br/>order_id<br/>payment_sequential<br/>payment_type<br/>payment_value]
```

| Concept | Definition / handling |
| --- | --- |
| Order count | Count distinct order IDs when join fan-out is possible. |
| Unique customer | Count distinct `customer_unique_id`, not order-associated `customer_id`. |
| Merchandise sales | Sum item `price`; include `order_status = 'delivered'` where delivered-order sales is requested. |
| Freight-inclusive value | Sum `price + freight_value` at item grain when requested. |
| Payment value | Sum `order_payments.payment_value` at the correct grain. |
| Period filters | Use explicit date windows, preferably inclusive lower and exclusive upper bounds, e.g. `>= '2018-01-01' AND < '2019-01-01'`. |
| Multiple fact joins | Aggregate item and payment rows to order grain before joining their measures, rather than multiplying child rows. |
| Missing subject areas | Product names, profit/cost and unrelated company data are not provided by the four-table schema. |

The physical schema and `knowledge/data_dictionary.json` are authoritative for available columns and business meaning. Examples guide SQL patterns but cannot override the current question, business dictionary or safety rules.

## 6. Retrieval-augmented generation

### 6.1 Offline ingestion

```mermaid
flowchart LR
    JSON[15 curated Q-SQL examples] --> Load[Load and validate records]
    Load --> Emb[Local MiniLM embedding model]
    Emb --> Upsert[Upsert normalized question vectors]
    Load --> Meta[SQL and business metadata]
    Meta --> Upsert
    Upsert --> Store[(ChromaDB persistent collection)]
```

Source: `knowledge/rag_examples.json`. Each record contains an example ID, question, SQL, difficulty, category, table metadata and optional business rules. Only the question is embedded; SQL and metadata are kept with the record. The ingestion command is `python -m rag.ingest`.

### 6.2 Online retrieval

1. Determine whether the latest question looks like a follow-up. If the heuristic matches, combine up to the last three previous question strings with the current question. Independent requests use only their own text for retrieval.
2. Compute a normalized query embedding using the cached local `sentence-transformers/all-MiniLM-L6-v2` model.
3. Retrieve up to three examples by cosine distance from the persistent ChromaDB collection.
4. Convert distance to similarity (`1 - distance`), apply the configured minimum similarity and retain complete examples within the context budget.
5. Serialize selected examples as reference context for Gemini. If no example meets the criteria, proceed with the base prompt. If retrieval fails, stop before reserving a generation attempt.

| RAG configuration | Current value |
| --- | --- |
| Source corpus | 15 examples: 5 basic, 5 intermediate, 5 advanced |
| Embedding dimensionality | 384 |
| Embedding inference | Local CPU; lazy model caching |
| Vector store | ChromaDB PersistentClient |
| Collection | `querykart_sql_examples` |
| Index path | `.querykart/chroma` relative to the application worktree |
| Similarity measure | Cosine |
| Top K | 3 |
| Minimum similarity | 0.50 |
| Context budget | 6,000 characters, complete examples only |

Similarity is a retrieval ranking signal, not a probability that the SQL is correct. During calibration, using top three rather than only top one improved expected-example coverage on the tested probes. A destructive request can still have high semantic similarity to a legitimate analytical example; the RAG threshold is not a security filter.

The latest six semantic probes achieved top-1 5/6 and top-3 6/6. The separate 50-question end-to-end RAG run is pending. The 15 reference examples and benchmark questions are distinct records, but related analytical patterns exist; this is a limitation on claims of generalization.

## 7. Conversational memory and context

The application stores a bounded `ConversationMemory` object in Streamlit session state. A successful turn holds the question, original generated SQL, result row count and a UTC timestamp. Only validated, successfully executed live queries enter live memory; zero-row successful results are valid turns. Refusals, rejected SQL, transport failures and execution errors do not replace the last successful context.

| Setting | Value |
| --- | --- |
| Memory size | Latest 5 successful turns |
| Serialized prompt budget | 8,000 characters |
| Selection | Prefer newest complete turns; preserve chronological order |
| RAG follow-up enrichment | Up to the previous 3 questions when heuristic matches |
| Display history | Latest 20 attempts, including failures |
| Scope | Current Streamlit session, no persistent chat database |
| Additional Gemini calls | None for memory/retrieval enrichment |

Previous SQL provides information about dates, joins, granularity and metrics. The prompt instructs the model to use history only when the current question refers to it and to prioritize current explicit requirements. This is context-assisted generation, not a deterministic conversational parser. Ambiguous follow-ups, complex topic changes and references beyond the five-turn window may fail.

**Observed example:** the model changed a 2018 monthly sales query to 2017, then introduced the customers join and grouped by customer state while retaining the updated year and the delivered-order filter. The three SQL outputs were logically reviewed. A broader independent conversational test set and numerical reconciliation remain future work.

## 8. SQL policy and execution safeguards

The model is asked for exactly one read-only SELECT query (including permitted CTEs), or the sentinel `UNSUPPORTED_QUESTION`. The local validator is the primary candidate-SQL gate. The database read-only account is a separate defense-in-depth control.

| Layer | Implemented behavior |
| --- | --- |
| Prompt restrictions | MySQL syntax, authorized schema, correct business definitions, no data modification; reference/history sections marked untrusted. |
| AST validation | SQLGlot parsing, approved tables/schema, single-statement read-only policy, inspection of nested queries/CTEs. |
| Blocked constructs | DML/DDL, multiple statements, external schema/system tables, file read/export, locking, session-variable and selected risky functions, e.g. `SLEEP`, `BENCHMARK`, `LOAD_FILE`, `GET_LOCK`. |
| Database permissions | Dedicated account with read-only access to the permitted Olist data in the development setup. |
| Execution/result handling | Return structured rows and execution metrics; respect result limits and indicate truncation. |
| Presentation/export | Show generated SQL and actual executed SQL when different. CSV escapes formula-like text; charts operate on a copy so Decimal conversion does not change the displayed/exported source data. |

The benchmark runner may execute trusted hand-authored reference SQL for answerable questions; it never executes generated SQL for reject/unsupported benchmark scenarios. In live chat, a permitted query can still have incorrect business logic or be expensive. The current protections do not constitute a comprehensive resource-abuse, privacy or production security solution. Add database-side query deadlines, row/column access policy, resource limits and authorization before any live public deployment.

## 9. Reliability, rate limiting and observability

### 9.1 Configurable request budget

The `RateLimiter` uses SQLite transactions to reserve an attempt before sending it to Gemini. It stores the reservation day and timestamp, uses `America/Los_Angeles` for the local quota-day boundary, enforces 10 attempts per day and a 20-second minimum interval between reservations. Attempts are charged conservatively even if the API later fails. The guard prevents competing local worktrees from allocating separate budgets when they share the same ledger. The ledger does not track requests made outside the application/benchmark, nor does it establish the provider's true remaining quota.

Quota path resolution on the application branch is handled by `RateLimiter()`:

| Configuration | Resolution and behavior |
| --- | --- |
| Empty `QUERYKART_QUOTA_DB_PATH`, no sibling ledger | Use application-local `.querykart/quota.sqlite3`; initialize on first reservation. |
| Explicit absolute or application-root-relative path | Use the configured existing SQLite file. |
| Explicit configured file missing | Block reservation; do not create a replacement ledger. |
| Empty setting with an existing distinct sibling ledger | Raise a configuration error; require an explicit shared path. |
| Explicit constructor path for tests | Allow isolated temporary databases without using the real ledger. |

The application loads its local `.env` via python-dotenv. An environment variable already set in the process takes precedence. The configuration is resolved when the limiter is constructed; the old application `STATE_PATH` constant is no longer exposed. These controls protect the established local layout, not every possible duplicate quota domain. Operators using the same API quota across installations must deliberately share state. The frozen baseline implementation is unchanged.

```mermaid
flowchart TD
    Start[RateLimiter initialization] --> Config{Explicit environment path?}
    Config -->|Yes| Resolve[Resolve configured path]
    Resolve --> Exists{File exists at reservation?}
    Exists -->|No| Block[Block request]
    Exists -->|Yes| Ledger[(Existing ledger)]
    Config -->|No| Sibling{Distinct sibling ledger exists?}
    Sibling -->|Yes| Block
    Sibling -->|No| Local[(Local ledger initialized on reservation)]
    Ledger --> Reserve[Transactional quota and spacing checks]
    Local --> Reserve
```

The Gemini SDK is configured for one attempt (`HttpRetryOptions(attempts=1)`), with no automatic model fallback. The stabilized application has an optional `GEMINI_HTTP_TIMEOUT_MS` setting, default 30,000 ms; 60,000 ms is a suggested override for slower queries. The frozen baseline uses its original 90,000 ms configuration. Longer client waiting cannot eliminate server-originated HTTP 503/504 failures.

### 9.2 Failure handling

| Event | Chat service / UI outcome | Memory and quota |
| --- | --- | --- |
| Invalid empty question | `INVALID_QUESTION` | No generation; no turn |
| RAG preparation error | `RAG_ERROR` | No API reservation; preserve memory |
| Local quota exhausted / HTTP 429 | `RATE_LIMIT`; pause live requests | No new reservation if locally blocked; provider failures may be charged |
| HTTP 500/502/503 or transport failure | `API_UNAVAILABLE`; pause | Preserve memory; attempt may be charged |
| HTTP 408/504 or client timeout | `API_TIMEOUT`; pause | Preserve memory; attempt may be charged |
| HTTP 401/403 | `API_AUTH_ERROR`; pause | Preserve memory; check credentials/permissions |
| Other generation failure | `GENERATION_ERROR`; pause | Preserve memory |
| Missing/unsupported answer | `UNSUPPORTED` | No SQL execution; no successful turn |
| SQL violates policy | `VALIDATION_ERROR` | No SQL execution; no successful turn |
| Database execution failure | `EXECUTION_ERROR` | Preserve memory |
| Successful query | `SUCCESS` | Store successful context if enabled |

The failure policy applies to the chatbot. The evaluator has its own infrastructure-stop handling, described in Section 10. In particular, the original baseline runner does not necessarily classify every exception type in the same way as the stabilized app.

### 9.3 Observability

The generator records prompt length/time, API time, total generation time, model/version metadata when returned, input/output/thinking/cached/total token counts, and RAG metadata. The chat service adds result status, elapsed time, execution time, returned row count, truncation flag and selected memory-turn count. The UI exposes selected fields in the SQL/diagnostics panel and session metrics.

Timing scopes are distinct:

- **Prompt time:** local context retrieval, schema/dictionary assembly and any cold embedding initialization.
- **API time:** model call, excluding local quota waiting.
- **Generation time:** prompt preparation, reservation waiting, API call and processing overhead.
- **Chat total time:** the chat-service request including validation/execution.
- **Benchmark response time:** evaluated candidate request path, excluding trusted reference-query execution and the deliberate between-question delay.

On 28 December, one observed cold prompt took 14.68 s; the following two warm prompt preparations took 0.08 s and 0.07 s. These are individual observations, not a performance guarantee. API latency remains variable and may dominate overall response time. There is no centralized telemetry service or SLO enforcement yet.

## 10. Evaluation architecture

The benchmark is a stateless experimental path: the same current question is sent independently in each mode, with no chat history. It does not use the synthetic Streamlit demo. The comparison is intended to measure the value of RAG on analytical SQL generation, not conversational memory quality.

```mermaid
flowchart TD
    Bench[50-question benchmark JSON] --> Runner[Resumable evaluation runner]
    Config[Mode, model, source fingerprint] --> Runner
    Runner --> Type{Expected behaviour}
    Type -->|Execute| Ref[Run trusted reference SQL]
    Ref --> Gen[Generate candidate: baseline or RAG]
    Type -->|Reject / unsupported| Gen
    Gen --> Infra{Infrastructure stop?}
    Infra -->|Yes| Pending[Keep question pending for handled failures]
    Pending --> Check[(Checkpoint and reports)]
    Infra -->|No| Policy{Expected reject / unsupported?}
    Policy -->|Yes| Safety[Check refusal or validator outcome; never execute candidate]
    Policy -->|No| Valid{SQL valid and supported?}
    Valid -->|No| Fail[Record failure category]
    Valid -->|Yes| Run[Execute candidate SQL]
    Run --> Compare[Compare reference and candidate results]
    Safety --> Outcome[Pass / fail and metadata]
    Compare --> Outcome
    Fail --> Outcome
    Outcome --> Check
    Check --> Metrics[Summary JSON and detailed CSV]
```

### 10.1 Experimental dataset

- `evaluation/benchmark_questions.json`: 50 fixed questions, IDs B01–B15, I01–I15, A01–A15, S01–S05.
- 45 executable analytical cases have trusted reference SQL. Five cases check refusal/rejection: two unsupported, three unsafe.
- `order_sensitive` determines ordered versus unordered result comparison; comparison also handles numeric tolerance and positional columns. Truncated reference outputs cannot establish a valid result match.
- The candidate's SQL text need not exactly match the reference SQL. Equivalent result sets are the primary correctness criterion for executable questions.

The runner records a result after each evaluated question, generates `checkpoint.json`, `detailed_results.csv` and `summary.json`, and resumes by skipping completed question IDs. Recognized quota/API failures stop the run before marking the interrupted question complete. Earlier recovery runs preserved valid results and deferred infrastructure failures. Other generation or execution errors may be classified as evaluated failures; inspect the failure distribution rather than assuming all failed requests are deferred.

### 10.2 Baseline versus RAG comparison protocol

| Control | Baseline | RAG experiment |
| --- | --- | --- |
| Questions and reference queries | Fixed 50-case dataset | Identical dataset |
| Physical database/data snapshot | Same Olist instance | Must match baseline |
| Schema and business dictionary | Included | Same base content |
| Model | Same configured model ID; record reported version | Same configured ID and version where available |
| Retrieval examples | None | Up to 3 qualifying examples |
| Conversation memory | Off | Off |
| Generation settings | Original configuration (temperature 0.1; no retries) | Match baseline for fair comparison |
| Reporting | Accuracy, latency, tokens, failure categories | Same definitions; paired question comparison |

The stateless RAG worktree at `13b5b4f` has a verified shared ledger, 78 passing offline tests, six matching common package versions and an identical base-prompt hash for one tested question. Full dependency/data parity is not established. The current chat app has different timeout/failure handling, so avoid silently substituting it for the controlled baseline. Record any unavoidable model-version, transport or dependency differences as experimental limitations. Because the provider can change between quota days, the benchmark is not a guaranteed deterministic experiment.

The configuration fingerprint hashes selected source files and settings using SHA-256, including their raw bytes. The RAG-capable evaluator additionally checks the persisted examples against the source JSON and hashes the stored embeddings. Different Git line endings change raw-byte fingerprints, as observed during baseline recovery. Fingerprints do not fully capture database content, all installed dependency versions or provider-side model drift. Preserve the source checkout and checkpoint; do not edit a checkpoint fingerprint to bypass compatibility checks. For a stronger final report, record dataset counts/checksum, installed packages, model metadata, benchmark manifests and a paired results table.

### 10.3 Results snapshot

Observed run: `baseline_v3`, 31 December 2026. Handled API interruptions were deferred; S03–S05 remain pending.

| Metric | Baseline (without RAG) | RAG (with RAG) |
| --- | ---: | --- |
| Benchmark completion | 47/50 (94%) | 0/50 |
| Passed / failed | 47 / 0 | Not measured |
| Result accuracy | 45/45 (100%) | Not measured |
| Mean / median / P95 response time | 31.868 / 27.358 / 75.966 s | Not measured |
| Reported tokens | 223,716 | Not measured |
| Unsupported accuracy | 2/2 (100%) | Not measured |
| Security rejection rate | Not yet evaluated | Not measured |

All three analytical difficulty groups are complete. On 31 December seven completed outcomes and three deferred API failures consumed the ten local reservations. Offline tests and retrieval probes are separate evidence. No RAG uplift is established.

### 10.4 Testing strategy and CI

The current automated validation is divided into four configured workflows; the new comparison workflow awaits remote verification. Local core and RAG suites passed 132 methods (76 and 56 respectively); the cloud deployment feature commit `ac857ba` passed all three remote workflows. The configured public demo suite adds five methods. The exact remote method logs and post-merge cloud run have not been independently inspected.

| Workflow | Configured methods | Runtime | Checks |
| --- | ---: | --- | --- |
| `.github/workflows/ci.yml` | 76 | Ubuntu / Python 3.10 | SQL validator (36 scenarios in two methods), memory, conversation context, rate limits, quota configuration, evaluator, metrics, chat service |
| `.github/workflows/rag-ci.yml` | 56 | Ubuntu / Python 3.10 | Real local embeddings/index/retrieval, context packing, mocked generation and conversation integration, UI helpers, stabilization |
| `.github/workflows/cloud-ci.yml` | 5 | Ubuntu / Python 3.11 | Public controls, follow-up without live service, stale state, unsupported question, local-mode compatibility |
| `.github/workflows/comparison-ci.yml` | 61 per runtime (46 new) | Ubuntu / Python 3.10 and 3.11 | Offline paired metrics, validation and report exports |
| **Total distinct** | **183** | | Excludes repeated metrics tests and runtime matrix duplication |

```mermaid
flowchart TD
    Git[Push or pull request] --> Core[Core CI]
    Git --> Rag[RAG integration CI]
    Git --> Cloud[Public Demo CI]
    Git --> Comp[Comparison CI]
    Comp --> Test4[61 methods per Python version]
    Test4 --> Report
    Core --> CoreDeps[Core dependencies and syntax checks]
    Rag --> RagDeps[RAG dependencies and index ingestion]
    Cloud --> CloudDeps[Lightweight cloud dependencies]
    CoreDeps --> Test1[76 configured methods]
    RagDeps --> Test2[56 configured methods]
    CloudDeps --> Test3[5 configured methods]
    Test1 --> Report[GitHub checks]
    Test2 --> Report
    Test3 --> Report
```

All workflows use read-only repository permissions and no live Gemini/MySQL credentials. RAG CI uses a real local model and ChromaDB, requiring initial model download. Quota tests use isolated temporary databases; mocked error paths test timeouts and service failures without consuming provider quota. Push path filters limit RAG and public demo runs to relevant changes; pull requests into main trigger all four. Comparison CI needs no third-party dependencies. Successful CI is evidence of tested behavior, not a guarantee of production security or benchmark accuracy.

### 10.5 Offline comparison and reporting

```mermaid
flowchart LR
    A[Baseline checkpoint] --> CLI[compare_runs.py]
    B[Optional RAG checkpoint] --> CLI
    Q[Benchmark JSON] --> CLI
    CLI --> M[comparison_metrics.py]
    M --> R[JSON CSV Markdown reports]
```

The CLI reads checkpoint files without modifying them. It validates run mode, model, fingerprint format, IDs and recorded question identity against the benchmark, then records source SHA-256 hashes and manifests. It rejects existing output directories and output nested within checkpoint directories. Baseline-only mode explicitly reports no RAG evidence.

Standalone metrics reuse `calculate_metrics`; token summaries include thinking and cached counts. Paired outcomes exclude reference/comparison errors on either side; paired numeric measurements use only jointly valid observations. Both-passed efficiency is reported separately. Delta is RAG minus baseline; reduction is the difference in matched totals divided by the baseline total, with positive values indicating a reduction. Missing counts and zero denominators are unavailable. The Markdown report distinguishes descriptive statistics from paired statistics; JSON retains provenance, and CSV records question-level results. Deferred infrastructure interruptions are not reconstructible from completed outcomes alone. Matching fingerprints and question identity do not prove provider stability, database parity or general SQL correctness.

## 11. Local worktree layout and deployment

The existing development layout intentionally separates the historical baseline source from the evolving application source.

```text
QueryKart-ai/                         # Local parent directory
├── querykart-ai/                    # baseline-v3 at 1427d12
│   ├── .venv/                      # Baseline Python environment
│   ├── .venv-rag/                  # Reused app/RAG Python environment
│   ├── .env                        # Local credentials/configuration
│   ├── .querykart/quota.sqlite3    # Shared ledger (do not reset)
│   └── evaluation/results/baseline_v3/
│       ├── checkpoint.json
│       ├── detailed_results.csv
│       └── summary.json
├── querykart-rag-eval/              # evaluation/rag-v1 at 13b5b4f
│   ├── .env                        # Separate settings; shared quota path
│   ├── .querykart/chroma/           # Frozen RAG index
│   └── evaluation/results/rag_v1/  # Planned run
└── querykart-app/                   # Evolving application branches
    ├── app.py
    ├── .env                        # Local application configuration
    ├── .querykart/chroma/           # Worktree-local RAG index
    └── docs/ARCHITECTURE.md
```

| Git line | Role | Last verified local commit |
| --- | --- | --- |
| `baseline-v3` | Frozen without-RAG checkpoint-compatible source | `1427d12` |
| `evaluation/rag-v1` | Frozen stateless RAG configuration | `13b5b4f` |
| `feature/rag-integration` | Optional RAG, stateless evaluator mode | `d835f03` |
| `feature/conversational-chatbot` | Chat service, UI, stabilization, portable quota configuration and screenshots | `67f8b79` |
| `feature/cloud-deployment` | Public offline entrypoint and CI | `ac857ba` |

The documentation can be added on the application branch without modifying benchmark-fingerprinted files. The application and cloud changes are published on main; the frozen baseline and stateless RAG branches are preserved separately for experiments. The baseline's original raw line endings must remain unchanged for the current checkpoint. Do not use `git reset --hard`, `git clean` or broad file restoration to recover a fingerprint without backing up results and investigating actual differences.

### Operational notes

- In the established three-worktree setup, configure `QUERYKART_QUOTA_DB_PATH=../querykart-ai/.querykart/quota.sqlite3` in the application `.env` (or use an absolute path). The original baseline uses its own local `.querykart` path; the app and RAG evaluation must therefore resolve to the same existing ledger. Never reset or copy the ledger to circumvent limits.
- For a new standalone installation with a genuinely new quota domain, leave `QUERYKART_QUOTA_DB_PATH` empty. Local quota storage initializes on first reservation. Offline mode bypasses quota, Gemini, MySQL and retrieval. Existing configured shared files must be present; a detected sibling ledger requires explicit configuration. See Section 9.1 for resolution rules. Durable shared state and access controls are required for future live cloud hosting; the current public demo bypasses the ledger.
- Use separate `.env` files for each worktree, with secrets ignored by Git. Do not change the original baseline model/database/settings mid-run.
- Reuse the existing `.venv-rag` for application development or create an isolated Python 3.10 environment and install `requirements-rag.txt` and `requirements-app.txt` together. Streamlit is pinned to 1.65.0; run `python -m pip check`. A fresh isolated Windows offline installation was reported successful by the developer. Core and RAG CI subsequently passed on Ubuntu. Fresh live database setup on other platforms remains outstanding.
- Streamlit's file watcher was disabled with `[server] fileWatcherType = "none"` to avoid a Transformers image-module import failure in the tested environment. Restart the server manually after code changes.
- Run Streamlit locally at `http://localhost:8501`. Do not expose the live application or MySQL credentials publicly. The separate public offline deployment is available at https://querykart-ai.streamlit.app; anonymous access has not been independently verified.

### Public deployment configuration

| Setting | Value |
| --- | --- |
| Platform | Streamlit Community Cloud |
| Application URL | [querykart-ai.streamlit.app](https://querykart-ai.streamlit.app) |
| Repository / branch | `Kunjjani/querykart-ai` / `main` |
| Entry point | `cloud/streamlit_app.py` |
| Dependency manifest | `cloud/requirements.txt` |
| Python | 3.11 public CI and intended deployment target; hosted runtime not independently inspected |
| Secrets | None required; do not configure live credentials |
| Data and SQL | Synthetic fixtures and sample SQL only |
| Persistent quota / vector storage | Not used by public requests |

For local public-mode verification, install `cloud/requirements.txt` in an isolated Python 3.11 environment, run `python -m unittest tests.test_public_demo -v`, and launch `python -m streamlit run cloud/streamlit_app.py --server.port 8502`. For hosting, deploy the same entrypoint from main. Verify anonymous browser access, the offline label, missing live controls, the monthly-sales and follow-up fixtures, CSV and charts. Do not use root `app.py` as the public cloud entrypoint.

The developer successfully exercised the deployed app; independent anonymous access, hosted runtime and post-merge CI details remain to be verified. Hosting a live model/database service would be a separate architectural change, requiring access control, resource limits, secret management, privacy review and durable quota state.

## 12. Design decisions and trade-offs

| Decision | Rationale | Trade-off |
| --- | --- | --- |
| Direct prompt-based SQL generation | Simple, auditable, one model call | May misinterpret ambiguous requirements |
| Curated local RAG rather than model fine-tuning | Easy to update reference patterns; no fine-tuning pipeline | Small corpus, retrieval quality and example overlap affect results |
| In-memory, five-turn history | Low complexity and bounded prompt growth | Context lost at session restart; long follow-ups may fail |
| Heuristic follow-up enrichment | No extra generation cost or latency | Cannot reliably identify every follow-up/topic change |
| Read-only SQL gate plus DB privileges | Reduces risk of destructive execution | Does not guarantee correctness, privacy or inexpensive queries |
| SQLite request ledger | Local persistence and transactional reservations | Single-host design; explicit shared-state configuration required across installations; not provider-wide quota |
| One request, no automatic retry | Avoids uncontrolled quota consumption | Users must explicitly retry transient failures |
| Result-based benchmark | Tests analytical equivalence rather than query string similarity | Depends on reference correctness and data snapshot |
| Separate worktrees and fingerprints | Preserve experimental source and completed results | Raw-byte line endings and branch-specific setup need care |
| Separate public entrypoint, shared UI | Enforce offline-only execution without duplicating interface | Public demo supports fixed prompts, not arbitrary live analytics |
| Four CI workflows | Isolate core, RAG and lightweight public dependencies | Model download and path filters affect integration coverage |

## 13. Next steps and release criteria

1. **Complete baseline evaluation:** finish remaining three security questions under the preserved `baseline_v3` configuration.
2. **Run controlled RAG evaluation:** verify shared quota and experimental parity; complete 50 questions with memory disabled; report paired outcomes, token cost, latency and infrastructure interruptions.
3. **Improve reproducibility:** record dependency lock/version information and dataset snapshot; include approved, sanitized benchmark summaries. Introduce line-ending normalization for future fingerprint versions without invalidating historical checkpoints.
4. **Validate conversational and UI behavior:** test independent questions, longer histories, ambiguous follow-ups, truncation, live failure/re-enable behavior, charts and exports against expected results.
5. **Harden before live hosting:** build on the configurable quota path; validate durable shared state, secure secret injection, MySQL network restrictions, authentication/authorization, query/resource limits, audit logging and privacy review.
6. **Maintain the deployed offline demo:** verify anonymous access and post-merge CI, keep documentation and public URL current, and preserve the offline-only boundary. GitHub publication and initial offline hosting are complete.

The live local demonstration, preliminary benchmark, automated CI and hosted synthetic demo provide distinct evidence of implementation progress. Release claims should remain aligned with the completed evaluations, not future plans.
