# QueryKart AI

An AI-powered conversational analytics engine that converts natural-language questions into SQL queries, executes them against the Olist e-commerce database, and retrieves business insights.

## Project Overview

QueryKart AI enables users to interact with relational databases using natural language without manually writing SQL queries.

The application combines Generative AI, dynamic database schema extraction, business metadata, SQL validation and secure database execution.

## Current Features

- Natural language to SQL generation using Gemini
- Dynamic MySQL database schema extraction
- Business data dictionary and metric definitions
- SQL syntax parsing and security validation using SQLGlot
- Support for joins, CTEs, subqueries and window functions
- Read-only database connectivity
- Query execution timeout
- Maximum result-size restriction
- Unsupported question handling
- API retries with exponential backoff
- Execution time monitoring
- Pandas-based result retrieval

## Architecture

```mermaid
flowchart TD
    A[User Question] --> B[Prompt Builder]
    C[Dynamic Database Schema] --> B
    D[Business Data Dictionary] --> B
    B --> E[Gemini API]
    E --> F[Generated SQL]
    F --> G[SQL Validator]
    G --> H{Valid Query?}
    H -->|Yes| I[MySQL Executor]
    H -->|No| J[Reject Query]
    I --> K[Pandas DataFrame]
    K --> L[Business Results]
```

## Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python |
| Large Language Model | Google Gemini |
| Database | MySQL |
| SQL Parser | SQLGlot |
| Data Processing | Pandas |
| Credential Management | Python-dotenv |
| Testing | unittest |
| Version Control | Git and GitHub |

## Dataset

Brazilian E-Commerce Public Dataset by Olist.

The current implementation uses four tables:

- customers
- orders
- order_items
- order_payments

Dataset source:
https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce

## Project Structure

```text
querykart-ai/
├── database/
│   ├── __init__.py
│   ├── connection.py
│   ├── schema.py
│   └── executor.py
├── knowledge/
│   └── data_dictionary.json
├── llm/
│   ├── __init__.py
│   ├── prompts.py
│   └── sql_generator.py
├── security/
│   ├── __init__.py
│   └── sql_validator.py
├── tests/
│   ├── __init__.py
│   └── test_sql_validator.py
├── .env.example
├── .gitignore
├── requirements.txt
├── sample.py
├── LICENSE
└── README.md
```

## Installation

Clone the repository:

```bash
git clone https://github.com/Kunjjani/querykart-ai.git
cd querykart-ai
```

Create a virtual environment:

```bash
python -m venv .venv
```

Activate the virtual environment on Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Create a local `.env` file using `.env.example` as a template.

Configure your Gemini API key and MySQL database credentials.

Import the required Olist tables into MySQL and configure a dedicated read-only database user.

## Usage

```bash
python sample.py
```

Example question:

```text
How many orders were placed in January 2018?
```

Example result:

```text
total_orders
7269
```

## Initial Testing Results

| Test Scenario | Status |
|---|---|
| Basic aggregation | Passed |
| Multi-table joins and ranking | Execution passed |
| Monthly sales aggregation | Execution passed |
| Result-size restriction | Passed |
| Unsupported question handling | Passed |
| Destructive request prevention | Passed |

SQL validator regression testing: 36 out of 36 scenarios passed.

## Security

The application implements multiple security layers:

- Read-only SQL validation
- Authorized table restrictions
- Dangerous SQL operation restrictions
- Dangerous function restrictions
- Dedicated read-only MySQL account
- Read-only transactions
- Query execution timeout
- Maximum output row limit

Credentials are stored locally and excluded from version control.

## Development Roadmap

- [x] Environment setup
- [x] Gemini API integration
- [x] MySQL connectivity
- [x] Dynamic schema extraction
- [x] Business data dictionary
- [x] Text-to-SQL generation
- [x] SQL validation and execution
- [x] Initial functional testing
- [ ] Automated SQL accuracy evaluation
- [ ] RAG-based few-shot learning
- [ ] Conversational memory
- [ ] Self-correcting SQL generation
- [ ] Streamlit chatbot interface
- [ ] Automated data visualization
- [ ] Performance optimization
- [ ] Cloud deployment

## Current Limitations

- Gemini API response times vary.
- Conversational memory is not yet implemented.
- The application currently operates through a command-line interface.
- Broader SQL accuracy and security testing is required.
- The application is a development prototype, not a production-ready system.

## License

The project source code is licensed under the MIT License.
The Olist dataset remains subject to its original dataset license.