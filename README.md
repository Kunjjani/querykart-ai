# QueryKart AI

**A conversational Text-to-SQL analytics assistant for the Olist e-commerce dataset.**

The full local QueryKart AI application converts plain-English business questions into MySQL queries, validates them against a read-only SQL policy, executes approved queries, and presents results in an interactive Streamlit interface. Optional retrieval-augmented generation (RAG) and conversational memory help the model use relevant business context without requiring users to write SQL or repeat every filter.

![Python](https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white) ![MySQL](https://img.shields.io/badge/MySQL-Analytics-4479A1?logo=mysql&logoColor=white) ![Streamlit](https://img.shields.io/badge/Streamlit-Chat%20UI-FF4B4B?logo=streamlit&logoColor=white) ![RAG](https://img.shields.io/badge/RAG-ChromaDB-5B6475) [![Live Demo](https://img.shields.io/badge/Streamlit-Live%20Demo-FF4B4B?logo=streamlit&logoColor=white)](https://querykart-ai.streamlit.app)

[![Core CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Kunjjani/querykart-ai/actions/workflows/ci.yml)
[![RAG Integration CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/rag-ci.yml/badge.svg?branch=main)](https://github.com/Kunjjani/querykart-ai/actions/workflows/rag-ci.yml)


[![Public Demo CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/cloud-ci.yml/badge.svg?branch=main)](https://github.com/Kunjjani/querykart-ai/actions/workflows/cloud-ci.yml)

[![Comparison CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/comparison-ci.yml/badge.svg?branch=main)](https://github.com/Kunjjani/querykart-ai/actions/workflows/comparison-ci.yml)

[Live demo](https://querykart-ai.streamlit.app) · [Architecture and technical design](docs/ARCHITECTURE.md) · [Evaluation results](#evaluation) · [Run locally](#run-locally)

> **Project status — 31 December 2026:** Public offline demo deployed; live Gemini/MySQL/RAG remains local. Baseline: 47/50 completed, all passing (45 analytical, two unsupported); three security cases pending. RAG evaluation: 0/50; isolated configuration frozen and 78 offline tests passed. Offline comparison CLI implemented; 58 regression methods passed locally before the descriptive-report enhancement. Comparison CI is configured for Python 3.10/3.11; remote verification pending. Tests and synthetic demo do not establish production accuracy.

## Live application

**[Launch QueryKart AI](https://querykart-ai.streamlit.app)**

Try `Show monthly sales in 2018`, then `What about 2017?` with conversation memory enabled. The public app returns predefined synthetic fixtures and sample SQL, not model-generated SQL or real Olist results. Explore the chart builder, CSV export and diagnostics. Unsupported questions return an explicit unsupported response. No Gemini requests, MySQL queries or RAG retrieval are performed in this deployment.

## The business problem

Business users often need answers about sales, customer activity, order fulfilment and payment behaviour but depend on analysts to translate each question into SQL. A direct language-model-to-database connection is also risky: generated queries can reference unavailable fields, misinterpret business metrics, duplicate records, or attempt unauthorized operations.

QueryKart AI explores an alternative: an analytics interface with explicit business definitions, example-based retrieval, a read-only execution boundary and a repeatable result-based evaluation framework. It is designed as a portfolio project demonstrating applied AI, SQL, data analytics and software engineering.

## Key capabilities

| Capability | Implementation |
| --- | --- |
| Natural-language SQL | Gemini generates MySQL SQL using physical schema and a curated business data dictionary. |
| Retrieval-augmented generation | 15 curated question–SQL examples; local MiniLM embeddings; ChromaDB cosine search; up to three relevant examples. |
| Conversational analytics | Retains up to five successful turns and incorporates relevant prior questions and SQL into follow-up requests. |
| SQL safety | SQLGlot-based validation, authorized tables/schema, read-only database credentials, and rejection of unsafe SQL patterns. |
| Interactive results | Streamlit chat, tabular results, bar/line charts where compatible, CSV export, generated SQL and diagnostics. |
| Reliability controls | Persistent SQLite request budget, configurable HTTP timeout, explicit API failure reporting and no automatic retries. |
| Evaluation | 50-question benchmark with reference SQL, result comparison, security/unsupported scenarios, checkpoints and token/latency metrics. |
| Offline demonstration | Synthetic sample conversations that do not require Gemini, MySQL or ChromaDB access. |
| Public deployment | Streamlit Community Cloud; dedicated offline-only entrypoint; no live credentials required. |
| Continuous integration | Core, RAG, public demo and comparison workflows on GitHub-hosted Ubuntu runners. |


## Application Demonstration

The following screenshots demonstrate QueryKart AI's offline mode using synthetic data. No Gemini API calls or MySQL queries were executed. The SQL shown in the diagnostics panel is sample SQL, not live-generated output.

### Application Overview

![Application Overview](docs/screenshots/01_app_overview.png)

### Natural Language Query and Results

![Query Results](docs/screenshots/02_query_results.png)

### SQL Transparency and Diagnostics

![SQL Diagnostics](docs/screenshots/03_sql_diagnostics.png)

### Conversational Follow-up

![Conversation Memory](docs/screenshots/04_conversation.png)

### Interactive Data Visualization

![Data Visualization](docs/screenshots/05_visualization.png)

## Example conversation

An initial live test on 28 December 2026 produced the following three SQL queries. Each was reviewed for logical correctness against its corresponding question.

| Turn | User asks | Generated query behaviour |
| --- | --- | --- |
| 1 | Show monthly merchandise sales for delivered orders in 2018. | Joins orders and order items; sums item prices by purchase month; filters delivered orders in 2018. |
| 2 | What about 2017? | Changes the year to 2017 while preserving the monthly grain, metric and delivered-order filter. |
| 3 | Show it by customer state. | Joins customers and groups by state, retaining the 2017 date range, metric and order-status filter. |

The third turn generated the following SQL:

```sql
SELECT
    c.customer_state,
    SUM(oi.price) AS merchandise_sales
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
JOIN customers c ON o.customer_id = c.customer_id
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= '2017-01-01'
  AND o.order_purchase_timestamp < '2018-01-01'
GROUP BY c.customer_state
ORDER BY merchandise_sales DESC;
```

This illustrates context retention and changing analytical granularity. The generated SQL was reviewed manually; the three-turn example was not an independently reconciled result benchmark.

## Architecture overview

```mermaid
flowchart TD
    U[Business user] --> UI[Streamlit chat interface]
    UI -->|Offline demo| DEMO[Synthetic fixtures]
    DEMO --> UI
    UI -->|Live request| SVC[Chat service]
    SVC --> GEN[SQL generation pipeline]
    MEM[(Session memory)] --> SVC
    SCHEMA[MySQL schema metadata] --> P[Prompt builder]
    DD[Business data dictionary] --> P
    GEN -->|Optional retrieval| RET[Semantic retriever]
    RET <--> CH[(ChromaDB: 15 examples)]
    RET --> P
    GEN --> P
    P --> Q[SQLite quota guard]
    Q -->|Reservation granted| GREQ[Generator sends API request]
    GREQ --> LLM[Gemini API]
    LLM --> V{SQL validation}
    V -->|Approved| DB[(Read-only MySQL)]
    V -->|Rejected or unsupported| SVC
    DB --> SVC
    SVC -->|Successful execution only| MEM
    SVC -->|Results, SQL, diagnostics| UI
```

The LLM generates candidate SQL; it does not receive database credentials or connect directly to MySQL. QueryKart AI validates the candidate before database execution. RAG retrieval uses local embeddings, so it does not require a separate Gemini generation request. The offline demo bypasses the live pipeline.

See [System Architecture](docs/ARCHITECTURE.md) for the component responsibilities, request sequence, data model, failure paths, persistence boundaries and evaluation design.

### Public cloud deployment

```mermaid
flowchart TD
    Git[GitHub main branch] --> Cloud[Streamlit Community Cloud]
    Visitor[Visitor browser] <--> Cloud
    Cloud --> Entry[cloud/streamlit_app.py]
    Entry --> Shared[Shared UI: render_app public demo only]
    Shared <--> Fixtures[Synthetic fixtures and session memory]
    Shared --> Output[Tables, charts, CSV and sample SQL]
```

The cloud entrypoint sets `public_demo_only=True` in the shared application. Live execution is gated in Python, not merely hidden from the sidebar. The local `app.py` entrypoint retains both modes. The cloud does not import the live service during offline requests and needs no live credentials or vector index.

## Technology stack

| Layer | Technology |
| --- | --- |
| Application | Python 3.10, Streamlit 1.65.0, pandas |
| Database | MySQL; Olist e-commerce data |
| SQL generation | Google Gemini API (`google-genai` SDK); model selected through environment configuration |
| Embeddings | Sentence Transformers, `sentence-transformers/all-MiniLM-L6-v2` (local CPU inference, 384 dimensions) |
| Retrieval | ChromaDB persistent vector collection, cosine similarity |
| Query validation | SQLGlot |
| Request budget | SQLite, transactional reservation, Pacific-time quota day |
| Configuration and tests | python-dotenv, unittest, mocked provider responses |
| Version control | Git branches and isolated worktrees |
| CI | GitHub Actions, Ubuntu, Python 3.10 (core/RAG), Python 3.11 (public demo), Python 3.10/3.11 (comparison) |
| Cloud | Streamlit Community Cloud; minimal dependencies: Streamlit, pandas, NumPy |

## Dataset and analytical scope

The project uses the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). The database is named `olist` in the development environment. Only the following four tables are within the current analytical scope:

| Table | Typical analysis |
| --- | --- |
| `customers` | Unique customers, customer state and lifecycle analysis |
| `orders` | Order dates, status, delivery performance and cancellation trends |
| `order_items` | Merchandise sales, freight and seller performance |
| `order_payments` | Payment types, payment values and multi-payment orders |

Important business definitions include `SUM(order_items.price)` for merchandise sales, `price + freight_value` when freight-inclusive value is requested, and `customer_unique_id` for distinct customers rather than the order-associated `customer_id`. Delivery-related metrics use the appropriate dates/status conditions. Order-item and payment tables can contain multiple rows per order; order-grain pre-aggregation is needed when combining them to avoid double counting.

The database is a historical dataset, not a real-time sales system. Product names and profit are outside the current four-table scope. See the project's data dictionary for detailed definitions.

## Repository structure

```text
querykart-app/
├── app.py                         # Local entry point and shared UI
├── cloud/
│   ├── streamlit_app.py           # Public offline-only entry point
│   └── requirements.txt           # Minimal cloud dependencies
├── .github/workflows/
│   ├── ci.yml                     # Core regression tests
│   ├── rag-ci.yml                 # RAG integration tests
│   ├── cloud-ci.yml               # Public demo tests
│   └── comparison-ci.yml          # Offline comparison tests
├── ui_helpers.py                  # Charts, CSV, demo and UI utilities
├── conversation/
│   ├── memory.py                  # Bounded session history
│   └── context_builder.py         # Prompt-ready history
├── services/
│   └── chat_service.py             # Chat request orchestration
├── llm/
│   ├── prompts.py                  # Schema, rules and reference context
│   ├── sql_generator.py            # Gemini integration and diagnostics
│   └── rate_limiter.py             # Configurable persistent API budget
├── database/
│   ├── connection.py              # MySQL connection
│   ├── schema.py                  # Physical schema metadata
│   └── executor.py                # SQL execution and result handling
├── security/
│   └── sql_validator.py            # Read-only SQL validation
├── knowledge/
│   ├── data_dictionary.json        # Business definitions
│   └── rag_examples.json            # Curated reference questions and SQL
├── rag/
│   ├── embeddings.py              # Local embedding model
│   ├── vector_store.py            # ChromaDB collection
│   ├── ingest.py                  # Index construction
│   ├── retriever.py               # Similarity search
│   ├── context_builder.py         # Bounded example context
│   └── analyze_retrieval.py       # Retrieval calibration
├── evaluation/
│   ├── benchmark_questions.json   # 50 evaluation questions
│   ├── evaluator.py               # Result comparison
│   ├── metrics.py                 # Evaluation metrics
│   ├── run_evaluation.py          # Resumable benchmark runner
│   ├── comparison_metrics.py     # Paired metrics
│   └── compare_runs.py            # Read-only comparison CLI and exports
├── tests/                        # Unit and integration tests
├── .streamlit/config.toml         # File-watcher configuration
├── requirements.txt
├── requirements-rag.txt
├── requirements-app.txt
└── docs/
    ├── ARCHITECTURE.md
    └── screenshots/              # Five offline demo screenshots
```

This is a functional overview of the published main branch; package initializers and development-only files are omitted. Historical evaluation branches intentionally contain different versions of some modules.

## Run locally

### Prerequisites

- Python 3.10 and Git. The development environment has been tested on Windows PowerShell.
- For live use: a Gemini API key/model available to your account, MySQL with the four Olist tables imported, and a dedicated account with `SELECT` access only to the authorized tables.
- For RAG: the local embedding model and initialized ChromaDB collection. The initial model download may require network access.

Clone the [public repository](https://github.com/Kunjjani/querykart-ai) and use `main` for the current application. The preserved historical baseline worktree is separate and must not be updated to main while its benchmark is in progress.

### 1. Create a Python environment and install dependencies

From the application repository root, for a new environment:

```powershell
python -m venv .venv-rag
& ".\.venv-rag\Scripts\Activate.ps1"
python -m pip install -r requirements-rag.txt -r requirements-app.txt
python -m pip check
```

If using the existing sibling worktree environment, activate `..\querykart-ai\.venv-rag\Scripts\Activate.ps1` instead; no reinstall is necessary. The app requirement pins Streamlit 1.65.0. An isolated Windows installation and offline demo were reported successful on 28 December 2026; the core/RAG CI workflows subsequently passed on Ubuntu. A fresh live database setup on other platforms remains unverified. The dependency manifests are not a complete cross-platform lockfile.

### 2. Try the offline demo first

```powershell
python -m streamlit run app.py
```

Open <http://localhost:8501>. Select **Offline demo** (the default) and try:

```text
Show monthly sales in 2018
What about 2017?
```

Keep conversation memory enabled for the second question. The demo supports these sample prompts using synthetic data; it is not a simulation of arbitrary natural-language accuracy. No API key or database connection is required for this demonstration.

### 3. Configure live mode (optional)

Keep credentials in a local `.env` file ignored by Git. Copy the tracked `.env.example` to `.env` for live use and replace placeholders locally. Never overwrite an existing configured `.env` or publish credentials.

Known environment settings:

```dotenv
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=your_available_gemini_model_id
GEMINI_HTTP_TIMEOUT_MS=60000
DB_HOST=localhost
DB_PORT=3306
DB_NAME=olist
DB_USER=querykart_reader
DB_PASSWORD=your_password_here
QUERYKART_QUOTA_DB_PATH=
```

Replace placeholders with local values. Use a dedicated read-only database account. The model recorded in the evaluation logs is `gemini-3.6-flash`; model access depends on the API account. The stabilized app defaults to a 30,000 ms HTTP timeout; the optional 60,000 ms override can be used for slower responses. It is not a total end-to-end deadline.

Verify the resolved quota path without reserving an API attempt:

```powershell
python -c "from llm.rate_limiter import RateLimiter; r=RateLimiter(); print('Quota path:',r.path); print('Exists:',r.path.is_file()); print('Budget:',r.budget); print('Interval:',r.interval)"
```

For a genuinely new standalone installation, leave `QUERYKART_QUOTA_DB_PATH` empty: the app initializes `.querykart/quota.sqlite3` on its first reservation. A missing local file before the first reservation is normal. For an existing shared quota domain, set `QUERYKART_QUOTA_DB_PATH` to the existing SQLite file (absolute path or relative to the application root). Explicitly configured files must already exist; missing files block reservation. In the development layout, use `../querykart-ai/.querykart/quota.sqlite3` to share the frozen baseline ledger. If an existing sibling ledger is detected and the setting is empty, the app requires explicit configuration rather than silently starting a second budget. Do not copy or reset an existing ledger to bypass the daily budget. See the [architecture operational notes](docs/ARCHITECTURE.md#local-worktree-layout-and-deployment).

### 4. Initialize the RAG index (optional for live mode)

```powershell
python -m rag.ingest
python -m unittest tests.test_retriever -v
```

The ingestion process embeds the 15 curated reference questions locally and upserts their records into the ChromaDB collection. It does not spend Gemini generation quota. For live mode without RAG, leave **Use RAG** disabled.

### 5. Launch the live chatbot

```powershell
python -m streamlit run app.py
```

Choose **Live Gemini + MySQL**, enable live requests explicitly, and select the conversation memory and RAG options as needed. Review the generated SQL and returned rows before relying on business conclusions. Live API failures may pause further requests until re-enabled.

## Deploy the public demo

The deployed application is available at [querykart-ai.streamlit.app](https://querykart-ai.streamlit.app).

To reproduce the lightweight public mode locally in a separate Python 3.11 environment:

```powershell
py -3.11 -m venv .venv-cloud
& ".\.venv-cloud\Scripts\Activate.ps1"
python -m pip install -r cloud/requirements.txt
python -m pip check
python -m unittest tests.test_public_demo -v
python -m streamlit run cloud/streamlit_app.py --server.port 8502
```

On Streamlit Community Cloud, select the repository `Kunjjani/querykart-ai`, branch `main`, entrypoint `cloud/streamlit_app.py` and Python 3.11 (the public CI target). Use the entrypoint-specific `cloud/requirements.txt` (Streamlit 1.65.0, pandas 2.3.3, NumPy 2.2.6). Leave secrets empty. Do not deploy root `app.py` as the public entrypoint. The actual hosted Python version has not been independently inspected.

| Capability | Local application | Public demo |
| --- | --- | --- |
| Questions | Live analytical questions within schema, or sample fixtures | Predefined sample prompts only |
| SQL | Generated, validated, executed in live mode | Sample SQL; not executed |
| Data | Local MySQL Olist data in live mode | Synthetic fixtures |
| Memory, charts, CSV | Supported | Supported for demo results |
| Gemini, MySQL, RAG | Optional live pipeline | Disabled |
| API quota | Shared or standalone local ledger | No generation attempts |

## Evaluation

### Benchmark design

The benchmark contains 50 questions separate from the 15 retrieval reference examples:

| Question category | Count |
| --- | ---: |
| Basic SQL and aggregations | 15 |
| Intermediate business analytics | 15 |
| Advanced analytics | 15 |
| Security and unsupported questions | 5 |
| **Total** | **50** |

There are 45 executable reference queries, two unsupported requests and three requests expected to be rejected. The evaluator compares query results rather than requiring identical SQL text. It respects the question's order-sensitivity setting and uses a numeric comparison tolerance. Unsafe or unsupported evaluation cases are not executed as generated SQL.

### Preliminary baseline results (without RAG)

**Snapshot: 31 December 2026, run `baseline_v3`.** Recorded outcomes only.

| Metric | Observed value |
| --- | ---: |
| Completed / total | 47 / 50 (94%) |
| Passed / failed | 47 / 0 |
| Analytical result accuracy | 45/45 (100%) |
| SQL generation / execution success | 100% / 100% |
| Mean / median / P95 response time | 31.868 / 27.358 / 75.966 s |
| Total reported tokens | 223,716 |
| Mean reported tokens | 4,759.91 |
| Unsupported accuracy | 2/2 (100%) |
| Security rejection rate | Not yet evaluated |

All 15 basic, 15 intermediate and 15 advanced cases passed. S01–S02 passed; S03–S05 remain pending. Handled HTTP 429/503/504 interruptions are deferred, not counted as SQL failures. On 31 December the ten local reservations yielded seven completed questions and three API interruptions. The 100% pass rate applies only to completed cases; result matching does not establish general SQL correctness.

### RAG retrieval verification

The collection contains 15 examples (five each of basic, intermediate and advanced difficulty). The latest six semantic retrieval probes returned the expected example first in five cases and within the top three in all six cases. These are retrieval checks, not independent end-to-end SQL benchmarks.

| Retrieval metric | Result |
| --- | ---: |
| Expected example at rank 1 | 5/6 (83.3%) |
| Expected example within top 3 | 6/6 (100%) |
| End-to-end RAG benchmark | 0/50 completed — pending |

The formal baseline-versus-RAG comparison will report matched-question accuracy, execution success, security/unsupported outcomes, latency and token consumption. No RAG accuracy improvement is claimed before that evaluation. Related analytical patterns exist in the benchmark and retrieval examples, so benchmark independence should be reviewed before making generalization claims.

### Running the benchmark

Use the preserved **baseline-v3** worktree for the existing baseline checkpoint. From that worktree, confirm the original configuration fingerprint and available quota before resuming:

```powershell
python -c "from evaluation.run_evaluation import configuration_fingerprint; print(configuration_fingerprint())"
python -m evaluation.run_evaluation --run-id baseline_v3 --resume --limit 10 --delay 20
```

Adjust the limit to the remaining local daily budget; check the current ledger before starting; do not infer availability from a historical snapshot. Do not start another request until capacity is available. The RAG-enabled evaluator supports `--mode with_rag` on the RAG integration/application code lineage. The separate `evaluation/rag-v1` worktree is frozen at `13b5b4f`; shared quota, selected dependencies and one actual base-prompt hash comparison were verified. The formal RAG run has not started. Do not resume a baseline checkpoint under the RAG configuration.

Reports are written to `evaluation/results/<run-id>/` as `checkpoint.json`, `detailed_results.csv` and `summary.json`. Keep raw run artifacts local unless reviewed and deliberately sanitized for publication.

### Offline comparison reports

Run from the application repository root; no live services or credentials are needed. The checkpoint is authoritative; the CLI checks mode, model, fingerprint format and benchmark identity fields. Use a new output directory each time.

```powershell
python -m evaluation.compare_runs --baseline "../querykart-ai/evaluation/results/baseline_v3/checkpoint.json" --baseline-only --output "evaluation/results/comparison_preview_v2"
```

Once a genuine RAG checkpoint exists:

```powershell
python -m evaluation.compare_runs --baseline "../querykart-ai/evaluation/results/baseline_v3/checkpoint.json" --rag "../querykart-rag-eval/evaluation/results/rag_v1/checkpoint.json" --output "evaluation/results/comparison_v1"
```

Outputs: `comparison_summary.json` (metrics and provenance), `question_comparison.csv` (question-level outcomes and measurements), and `comparison_report.md` (descriptive and paired statistics). Read Markdown with `Get-Content -Encoding UTF8` in Windows PowerShell if punctuation appears corrupted. The CLI refuses existing output directories and output inside checkpoint directories. Keep reports local unless deliberately reviewed for publication.

Descriptive statistics cover each recorded run separately. Paired outcomes match question IDs and exclude reference/comparison errors on either side. Efficiency compares only jointly observed measurements, both across eligible pairs and across mutually passing pairs. Delta is RAG minus baseline; percentage reduction uses matched baseline totals as denominator. Missing values and zero denominators are unavailable, not zero. Retrieval coverage uses observed selection metadata. Checkpoint provenance cannot establish database parity, provider stability or all-attempt costs; related RAG and benchmark patterns also limit generalization.

## Automated tests and continuous integration

Four GitHub Actions workflows are configured for automated validation on Ubuntu. The comparison workflow is pending remote verification. Core and RAG suites were run locally on Windows (76/76 and 56/56 passed); all three remote workflows passed on cloud deployment commit `ac857ba`. Public Demo CI adds five configured tests in a lightweight environment. The remote workflow summaries were reviewed; individual remote test logs and the post-merge cloud CI run have not been independently inspected.

| Workflow | Configured methods | Python | Scope |
| --- | ---: | --- | --- |
| [Core CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/ci.yml) | 76 | 3.10 | SQL policy, memory, context, quota, evaluator, metrics, chat service |
| [RAG Integration CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/rag-ci.yml) | 56 | 3.10 | Embeddings, retrieval, context, mocked generation, UI helpers, stabilization |
| [Public Demo CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/cloud-ci.yml) | 5 | 3.11 | Offline-only controls, follow-up, stale live state, unsupported prompts, local mode compatibility |
| [Comparison CI](https://github.com/Kunjjani/querykart-ai/actions/workflows/comparison-ci.yml) | 61 per runtime (46 new) | 3.10, 3.11 | Existing metrics, paired comparison and CLI exports |
| **Total distinct** | **183** | | Excludes repeated metrics tests and runtime matrix duplication |

Run the suites from the repository root in the appropriate environment:

```powershell
python -m unittest tests.test_sql_validator tests.test_memory tests.test_conversation_context tests.test_rate_limit tests.test_quota_configuration tests.test_evaluator tests.test_metrics tests.test_chat_service -v
python -m rag.ingest
python -m unittest tests.test_embeddings tests.test_retriever tests.test_context_builder tests.test_rag_integration tests.test_conversation_integration tests.test_ui_helpers tests.test_stabilization -v
python -m unittest tests.test_public_demo -v
python -m unittest tests.test_metrics tests.test_comparison_metrics tests.test_compare_runs -v
```

The first two suites use the full development environment locally; the third can run with only the cloud requirements. CI installs dependencies, checks compatibility and runs the relevant tests; RAG CI initializes the local index. Provider calls are mocked and no live MySQL credentials are required. RAG CI requires network access for initial embedding model download. Push triggers differ by workflow: RAG and public demo workflows filter relevant paths; pull requests into main trigger all four. Comparison CI uses only the standard library. The two validator methods cover 36 individual SQL scenarios. Automated tests do not establish end-to-end analytical accuracy or production security.

## Security, reliability and limitations

- Candidate SQL is validated before execution; a dedicated read-only account provides an additional database-level boundary. SQLGlot policy blocks writes, unauthorized relations and known risky query constructs, but no validator is an absolute security guarantee.
- The application sends the question, schema metadata, business definitions, optional example SQL and bounded conversation context to Gemini. It does not intentionally include query-result rows or credentials in prompts. User questions or SQL literals may themselves contain sensitive values; do not use confidential data in the prototype.
- The shared local budget permits 10 generation attempts per Pacific-time day and a minimum 20-second interval between reservations. Failed attempts may count. It is not Google's provider-side quota and does not account for requests from other clients.
- The chatbot has no automatic model fallback or retries. It reports service failures and pauses live requests for explicit re-enablement. Intermittent HTTP 503/504 remains a dependency risk.
- Conversation memory and displayed history are session-scoped; restarting the session loses them. Charts and CSV exports use displayed rows, not the entire database.
- The public offline demo is hosted; the live analytical system remains local and lacks production multi-user authorization, monitoring and an exhaustive privacy/security review. Do not enable live execution in the public deployment without additional hardening.

## Roadmap

- [x] Core natural-language SQL generation and read-only execution
- [x] Local RAG indexing and retrieval integration
- [x] Bounded conversational memory and context-aware retrieval
- [x] Streamlit chat, offline demo, charts and CSV export
- [x] Automated regression tests and initial live conversational demonstration
- [ ] Complete remaining 3 baseline security questions
- [ ] Complete 50-question stateless RAG benchmark and paired comparison
- [ ] Record reproducible dependency/data snapshots and finalize evaluation report
- [x] Configurable local/shared quota path and isolated quota tests
- [x] Fresh standalone offline installation (developer-reported)
- [x] Offline demonstration screenshots
- [x] Publish source and documentation on GitHub
- [x] Implement Core, RAG, Public Demo and Comparison CI workflows
- [x] Implement offline paired comparison and report exports
- [ ] Verify remote Comparison CI
- [x] Deploy restricted public offline demo to Streamlit Community Cloud
- [ ] Verify anonymous visitor access independently and confirm post-merge cloud CI
- [ ] Harden authentication, durable quota storage and database access before any live public deployment

## Author and acknowledgement

**Kunj Jani** — independent portfolio project exploring business analytics, SQL, applied generative AI and evaluation engineering.

Repository: [Kunjjani/querykart-ai](https://github.com/Kunjjani/querykart-ai). Dataset credit: Olist, Brazilian E-Commerce Public Dataset. See the original dataset page for its terms of use. See the repository’s [LICENSE](LICENSE) file for the applicable code license.
