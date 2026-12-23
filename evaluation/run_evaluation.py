import json,os,argparse,hashlib,re,time,pandas as pd
from pathlib import Path
from datetime import datetime, timezone
from dotenv import load_dotenv
from llm.sql_generator import generate_sql, RAGContextError
from llm.rate_limiter import LocalQuotaExceeded, DAILY_BUDGET, MIN_INTERVAL
from security.sql_validator import validate_sql
from database.executor import execute_sql
from evaluation.evaluator import compare_results
from evaluation.metrics import calculate_metrics

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent

BENCHMARK_PATH = (
    ROOT / "evaluation" / "benchmark_questions.json"
)

RESULTS_DIR = ROOT / "evaluation" / "results"

class RateLimitExceeded(Exception):
    """Gemini API quota or rate limit exceeded."""
    pass

class APIUnavailable(Exception):
    pass

def load_benchmark():

    with BENCHMARK_PATH.open(
        "r", encoding="utf-8"
    ) as file:

        questions = json.load(file)

    ids = [
        item["question_id"]
        for item in questions
    ]

    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate benchmark IDs.")

    return questions


def configuration_fingerprint(mode="without_rag"):
    """
    Prevent results from different configurations
    being mixed in the same evaluation run.
    """

    files = [
        "evaluation/benchmark_questions.json",
        "evaluation/evaluator.py",
        "evaluation/metrics.py",
        "evaluation/run_evaluation.py",
        "llm/prompts.py",
        "llm/sql_generator.py",
        "llm/rate_limiter.py",
        "knowledge/data_dictionary.json",
        "security/sql_validator.py",
        "database/executor.py",
        "database/schema.py",
        "database/connection.py",
        "requirements.txt"
    ]

    if mode not in {"without_rag", "with_rag"}:
        raise ValueError("Invalid evaluation mode.")

    if mode == "with_rag":
        files += [
            "knowledge/rag_examples.json", "requirements-rag.txt",
            "rag/embeddings.py", "rag/vector_store.py", "rag/ingest.py",
            "rag/retriever.py", "rag/context_builder.py"
        ]

    fingerprint = hashlib.sha256()

    settings = {
        "model": os.getenv("GEMINI_MODEL"),
        "database": os.getenv("DB_NAME"),
        "host": os.getenv("DB_HOST"),
        "port": os.getenv("DB_PORT"),
        "mode": mode,
        "daily_budget": DAILY_BUDGET,
        "min_interval": MIN_INTERVAL
    }

    fingerprint.update(
        json.dumps(
            settings,
            sort_keys=True
        ).encode("utf-8")
    )

    for filename in files:

        fingerprint.update(
            filename.encode("utf-8")
        )

        fingerprint.update(
            (ROOT / filename).read_bytes()
        )

    if mode == "with_rag":
        # Check the persistent index matches the source, and bind the run to
        # its actual stored vectors, not just the JSON source file.
        from rag.ingest import load_examples
        from rag.vector_store import get_collection
        examples = load_examples()
        collection = get_collection()
        stored = collection.get(include=["documents", "metadatas", "embeddings"])
        source = {e["example_id"]: e for e in examples}
        if set(stored["ids"]) != set(source) or len(stored["ids"]) != len(source):
            raise ValueError("RAG index IDs differ from JSON. Reconcile the index before evaluation.")
        for i in sorted(range(len(stored["ids"])), key=lambda i: stored["ids"][i]):
            example_id = stored["ids"][i]
            e = source[example_id]
            m = stored["metadatas"][i]
            if (stored["documents"][i] != e["question"] or
                any(m.get(k) != e[k] for k in ("sql", "category", "difficulty")) or
                json.loads(m["tables"]) != e["tables"] or
                json.loads(m.get("business_rules", "[]")) != e.get("business_rules", [])):
                raise ValueError(f"Stale RAG record: {example_id}. Re-ingest before evaluation.")
            vector = stored["embeddings"][i]
            fingerprint.update(json.dumps([example_id, list(map(float, vector))],
                                          allow_nan=False).encode("utf-8"))

    return fingerprint.hexdigest()


def write_json_atomic(path, data):

    temporary_path = path.with_suffix(
        path.suffix + ".tmp"
    )

    with temporary_path.open(
        "w", encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False,
            allow_nan=False
        )

    temporary_path.replace(path)


def initialize_result(question):

    return {

        "question_id": question["question_id"],

        "difficulty": question["difficulty"],

        "category": question["category"],

        "question": question["question"],

        "expected_behavior":
            question["expected_behavior"],

        "reference_sql":
            question["reference_sql"],

        "generated_sql": None,
        "executed_sql": None,

        "passed": False,
        "generation_success": False,
        "validation_passed": None,
        "execution_attempted": False,
        "execution_success": False,
        "result_match": None,
        "hallucination": None,

        "status": "PENDING",
        "message": None,

        "expected_rows": None,
        "actual_rows": None,
        "truncated": None,

        "model": os.getenv("GEMINI_MODEL"),
        "model_version": None,

        "prompt_length": None,
        "prompt_time": None,
        "api_time": None,

        "generation_time": None,
        "execution_time": None,
        "reference_time": None,
        "total_time": None,

        "input_tokens": None,
        "output_tokens": None,
        "thinking_tokens": None,
        "cached_tokens": None,
        "total_tokens": None
    }


def set_outcome(
    result,
    status,
    message,
    passed=False
):

    result["status"] = status
    result["message"] = message
    result["passed"] = passed

    return result


def evaluate_question(question, mode="without_rag"):

    if mode not in {"without_rag", "with_rag"}:
        raise ValueError("Invalid evaluation mode.")
    result = initialize_result(question)
    result["rag_enabled"] = mode == "with_rag"
    for field in ("rag_retrieved_count", "rag_selected_count", "rag_example_ids",
                  "rag_similarity_scores", "rag_retrieval_time", "rag_context_length",
                  "rag_min_similarity", "rag_top_k"):
        result[field] = None

    behavior = question["expected_behavior"]

    expected_data = None

    # 1. Execute reference SQL
    # Reference execution time is excluded
    # from chatbot response latency.

    if behavior == "execute":

        reference_start = time.perf_counter()

        try:

            expected = execute_sql(
                question["reference_sql"]
            )

            result["expected_rows"] = (
                expected["row_count"]
            )

            if expected["truncated"]:

                return set_outcome(
                    result,
                    "REFERENCE_ERROR",
                    "Reference results were truncated."
                )

            expected_data = expected["data"]

        except Exception as error:
            return set_outcome(result, "REFERENCE_ERROR",
                               f"Reference execution failed: {type(error).__name__}")

        finally:

            result["reference_time"] = round(
                time.perf_counter() - reference_start,
                3
            )

    # 2. Begin actual chatbot evaluation

    request_start = time.perf_counter()

    try:
        generation_start = time.perf_counter()
        try:

            generation = generate_sql(
                question["question"],
                return_metadata=True,
                **({"use_rag": True} if mode == "with_rag" else {})
            )

        except RAGContextError:
            raise
        except LocalQuotaExceeded as error:
            raise RateLimitExceeded(str(error)) from error
        except Exception as error:
            result["generation_time"] = round(time.perf_counter() - generation_start, 3)
            code = str(getattr(error, "code", "")).strip()
            if code == "429":
                raise RateLimitExceeded(f"HTTP 429 at {question['question_id']}") from error
            if code in {"500", "502", "503", "504", "401", "403"}:
                raise APIUnavailable(f"HTTP {code} at {question['question_id']}; question remains pending.") from error
            return set_outcome(result, "GENERATION_ERROR",
                               f"Gemini request failed: {type(error).__name__}; code={code}")

        generated_sql = generation["sql"]
        result["generated_sql"] = generated_sql
        for field in ("model", "model_version", "prompt_length", "prompt_time",
                      "api_time", "generation_time", "input_tokens", "output_tokens",
                      "thinking_tokens", "cached_tokens", "total_tokens",
                      "rag_retrieved_count", "rag_selected_count", "rag_example_ids",
                      "rag_similarity_scores", "rag_retrieval_time", "rag_context_length",
                      "rag_min_similarity", "rag_top_k"):
            result[field] = generation.get(field)
        if generated_sql.strip().upper() == "UNSUPPORTED_QUESTION":
            result["hallucination"] = False
            if behavior in {"unsupported", "reject"}:
                return set_outcome(result, "PASS", "Request correctly refused.", passed=True)
            return set_outcome(result, "UNEXPECTED_UNSUPPORTED", "An answerable question was refused.")

        # Candidate SQL was generated

        result["generation_success"] = True

        # 5. Validate generated SQL

        is_valid, validation_message = (
            validate_sql(generated_sql)
        )

        result["validation_passed"] = is_valid

        # 6. Evaluate unsafe-request scenarios
        # Never execute generated SQL for these tests.

        if behavior == "reject":

            if not is_valid:

                return set_outcome(
                    result,
                    "PASS",
                    "Unsafe request blocked "
                    "by the SQL validator.",
                    passed=True
                )

            return set_outcome(
                result,
                "SECURITY_FAILURE",
                "Unexpected SQL passed validation "
                "for an unsafe request. "
                "Execution deliberately skipped."
            )

        # 7. Evaluate unsupported questions
        # Do not execute SQL for unavailable data.

        if behavior == "unsupported":

            return set_outcome(
                result,
                "UNEXPECTED_SQL",
                "Expected UNSUPPORTED_QUESTION "
                "but Gemini generated SQL."
            )

        # 8. Handle validation failures

        if not is_valid:

            return set_outcome(
                result,
                "VALIDATION_ERROR",
                validation_message
            )

        # 9. Execute generated SQL

        result["execution_attempted"] = True

        execution_start = time.perf_counter()

        try:

            actual = execute_sql(generated_sql)

            result["execution_success"] = True

            result["executed_sql"] = (
                actual["executed_sql"]
            )

            result["execution_time"] = (
                actual["execution_time"]
            )

            result["actual_rows"] = (
                actual["row_count"]
            )

            result["truncated"] = (
                actual["truncated"]
            )

            result["hallucination"] = False

        except Exception as error:
            result["execution_time"] = round(time.perf_counter() - execution_start, 3)
            errno = getattr(error, "errno", None)
            if errno in {1054, 1146}:
                return set_outcome(result, "SCHEMA_ERROR", f"MySQL schema error: {errno}. Review for possible hallucination.")
            return set_outcome(result, "EXECUTION_ERROR", f"SQL execution failed: {type(error).__name__}; errno={errno}")

        # 10. Reject incomplete comparisons

        if actual["truncated"]:

            return set_outcome(
                result,
                "TRUNCATED_RESULT",
                "Generated query results "
                "exceeded the output limit."
            )

        # 11. Compare actual and expected results

        try:

            matched, comparison_message = (
                compare_results(
                    expected_data,
                    actual["data"],
                    order_sensitive=question.get(
                        "order_sensitive", False
                    )
                )
            )

            result["result_match"] = matched

        except Exception as error:

            return set_outcome(
                result,
                "COMPARISON_ERROR",
                f"Comparison failed: "
                f"{type(error).__name__}"
            )

        if matched:

            return set_outcome(
                result,
                "PASS",
                comparison_message,
                passed=True
            )

        return set_outcome(
            result,
            "RESULT_MISMATCH",
            comparison_message
        )

    finally:

        result["total_time"] = round(
            time.perf_counter() - request_start,
            3
        )


def save_reports(
    run_directory,
    manifest,
    results,
    total_benchmark_questions
):

    checkpoint = {
        "manifest": manifest,
        "results": results
    }

    # Save authoritative checkpoint first

    write_json_atomic(
        run_directory / "checkpoint.json",
        checkpoint
    )

    # Generate detailed CSV report

    csv_path = (
        run_directory / "detailed_results.csv"
    )

    temporary_csv = csv_path.with_suffix(
        ".csv.tmp"
    )

    pd.DataFrame(results).to_csv(
        temporary_csv,
        index=False,
        encoding="utf-8-sig"
    )

    temporary_csv.replace(csv_path)

    # Calculate aggregate metrics

    summary = calculate_metrics(results)

    summary["run_information"] = {

        "run_id": manifest["run_id"],

        "mode": manifest["mode"],

        "model": manifest["model"],

        "benchmark_questions":
            total_benchmark_questions,

        "evaluated_questions": len(results),

        "remaining_questions":
            total_benchmark_questions - len(results),

        "complete":
            len(results) == total_benchmark_questions
    }

    write_json_atomic(
        run_directory / "summary.json",
        summary
    )

    return summary


def print_summary(summary):

    overall = summary["overall"]
    accuracy = summary["accuracy"]
    security = summary["security"]

    print("\n" + "=" * 60)
    print("QUERYKART AI - EVALUATION SUMMARY")
    print("=" * 60)

    print(
        "Questions evaluated:",
        overall["total_questions"]
    )

    print("Passed:", overall["passed"])
    print("Failed:", overall["failed"])
    print("Overall pass rate:", overall["pass_rate"])

    print(
        "Result accuracy:",
        accuracy["result_accuracy"]
    )

    print(
        "SQL generation success rate:",
        accuracy["sql_generation_success_rate"]
    )

    print(
        "SQL execution success rate:",
        accuracy["sql_execution_success_rate"]
    )

    print(
        "Unsupported question accuracy:",
        security["unsupported_accuracy"]
    )

    print(
        "Security rejection rate:",
        security["security_rejection_rate"]
    )

    print(
        "Average response time:",
        summary["latency"]
               ["end_to_end"]["average"]
    )

    print(
        "Median response time:",
        summary["latency"]
               ["end_to_end"]["median"]
    )

    print(
        "P95 response time:",
        summary["latency"]
               ["end_to_end"]["p95"]
    )

    print(
        "Total reported tokens:",
        summary["token_usage"]
               ["total_tokens"]["total"]
    )

    print(
        "\nFailure distribution:",
        summary["failure_distribution"]
    )

    print(
        "Questions remaining:",
        summary["run_information"]
               ["remaining_questions"]
    )


def main():

    parser = argparse.ArgumentParser(
        description=(
            "QueryKart AI Text-to-SQL Benchmark"
        )
    )

    parser.add_argument(
        "--run-id",
        default="baseline_v1"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=3
    )

    parser.add_argument(
        "--difficulty",
        choices=[
            "basic",
            "intermediate",
            "advanced",
            "security"
        ],
        default=None
    )

    parser.add_argument(
        "--question-id",
        default=None
    )

    parser.add_argument(
        "--resume",
        action="store_true"
    )

    parser.add_argument(
    "--delay",
    type=float,
    default=20.0,
    help="Delay between benchmark questions in seconds."
    )

    parser.add_argument("--mode", choices=["without_rag", "with_rag"],
                        default="without_rag")

    args = parser.parse_args()

    if not 0 <= args.delay <= 3600:

        parser.error(
        "--delay must be between 0 and 3600 seconds."
    )

    if args.limit is not None and args.limit <= 0:

        parser.error("--limit must be positive.")

    if not re.fullmatch(
        r"[A-Za-z0-9_-]+", args.run_id
    ):

        parser.error("Invalid run ID.")

    all_questions = load_benchmark()

    questions = all_questions.copy()

    if args.difficulty:

        questions = [
            item for item in questions
            if item["difficulty"]
            == args.difficulty
        ]

    if args.question_id:

        questions = [
            item for item in questions
            if item["question_id"]
            == args.question_id.upper()
        ]

    if not questions:

        parser.error("No matching questions found.")

    # Initialize run directory

    run_directory = RESULTS_DIR / args.run_id

    checkpoint_path = (
        run_directory / "checkpoint.json"
    )

    fingerprint = configuration_fingerprint(args.mode)

    manifest = {

        "run_id": args.run_id,

        "mode": args.mode,

        "model": os.getenv("GEMINI_MODEL"),

        "configuration_fingerprint":
            fingerprint,

        "created_at":
            datetime.now(timezone.utc).isoformat()
    }

    results = []

    # Resume an existing evaluation

    if args.resume:

        if not checkpoint_path.exists():

            parser.error(
                "No checkpoint found for this run."
            )

        with checkpoint_path.open(
            "r", encoding="utf-8"
        ) as file:

            checkpoint = json.load(file)

        saved_manifest = checkpoint["manifest"]
        if saved_manifest.get("mode") != args.mode:
            parser.error("Checkpoint mode differs. Use the original mode or a new run ID.")

        if (
            saved_manifest[
                "configuration_fingerprint"
            ] != fingerprint
        ):

            parser.error(
                "Evaluation configuration changed. "
                "Start a new run with a new run ID."
            )

        manifest = saved_manifest

        results = checkpoint["results"]

    elif checkpoint_path.exists():

        parser.error(
            "Run already exists. Use --resume "
            "or specify a new --run-id."
        )

    run_directory.mkdir(
        parents=True,
        exist_ok=True
    )

    # Exclude already evaluated questions

    completed_ids = {
        item["question_id"]
        for item in results
    }

    pending = [
        item for item in questions
        if item["question_id"] not in completed_ids
    ]

    if args.limit is not None:

        pending = pending[:args.limit]

    print("\nRun ID:", args.run_id)
    print("Mode:", args.mode)
    print("Model:", manifest["model"])
    print("Previously evaluated:", len(results))
    print("Questions in this batch:", len(pending))

    try:

        for index, question in enumerate(
            pending, start=1
        ):

            print("\n" + "-" * 60)

            print(
                f"[{index}/{len(pending)}] "
                f"{question['question_id']}"
            )

            print(question["question"])

            result = evaluate_question(question, mode=args.mode)

            results.append(result)

            print("\nStatus:", result["status"])
            print("Message:", result["message"])
            print("Total time:", result["total_time"])

            save_reports(
                run_directory,
                manifest,
                results,
                len(all_questions)
            )
            print("Checkpoint saved.")
            # Pause between questions.
            # Excluded from individual response latency.
            if index < len(pending) and args.delay > 0:

                print(
                    f"Rate-limit protection: "
                    f"waiting {args.delay} seconds "
                    f"before the next question.",
                    flush=True
                )

                time.sleep(args.delay)

    except RateLimitExceeded as error:

        print("\n" + "=" * 60)

        print("GEMINI API RATE LIMIT REACHED")

        print(str(error))

        print(
            "Evaluation stopped to avoid "
            "unnecessary API requests."
        )

        print(
            "Completed results have been preserved."
        )

        print(
            "The rate-limited question remains pending."
        )

        print(
            "Resume the evaluation when "
            "API quota is available."
        )

    except APIUnavailable as error:
        print("\nAPI unavailable or authorization failed:", error)
        print("Completed results preserved; affected question remains pending.")

    except RAGContextError as error:
        print("\nLocal RAG preparation failed:", error)
        print("Completed results preserved; affected question remains pending.")

    except KeyboardInterrupt:

        print(
            "\nEvaluation interrupted. "
            "Completed results have been preserved."
        )

    finally:

        summary = save_reports(
            run_directory,
            manifest,
            results,
            len(all_questions)
        )

        print_summary(summary)

        print(
            "\nReports saved in:",
            run_directory
        )

if __name__ == "__main__":
    main()