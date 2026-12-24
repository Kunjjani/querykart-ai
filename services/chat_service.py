"""Orchestrate one chat turn. No additional model calls for memory."""
import time
import httpx
from llm.sql_generator import generate_sql, RAGContextError
from llm.rate_limiter import LocalQuotaExceeded
from security.sql_validator import validate_sql
from database.executor import execute_sql
from conversation.context_builder import build_conversation_context


def process_question(question, memory, *, use_rag=True, use_memory=True, progress=None):
    start = time.perf_counter()
    notify = progress or (lambda message: None)
    result = dict(status="PENDING", question=question, sql=None, data=None,
                  row_count=0, truncated=False, rag_enabled=use_rag,
                  rag_examples=[], memory_enabled=use_memory, memory_turns_used=0,
                  generation_time=None, execution_time=None, total_time=None,
                  input_tokens=None, output_tokens=None, total_tokens=None,
                  message="")

    def finish(status, message):
        result.update(status=status, message=message,
                      total_time=round(time.perf_counter()-start, 3))
        return result

    if not isinstance(question, str) or not question.strip():
        return finish("INVALID_QUESTION", "Enter a non-empty business question.")
    try:
        context = build_conversation_context(memory) if use_memory else {"context":"", "selected_turns":0}
        result["memory_turns_used"] = context["selected_turns"]
        options = {"progress": progress} if progress is not None else {}
        generation = generate_sql(question, return_metadata=True, use_rag=use_rag,
                                  conversation_context=context["context"], **options)
    except LocalQuotaExceeded:
        return finish("RATE_LIMIT", "Local daily request budget reached.")
    except RAGContextError:
        return finish("RAG_ERROR", "Local reference retrieval failed. No generation request sent.")
    except (TimeoutError, httpx.TimeoutException):
        return finish("API_TIMEOUT", "Gemini request timed out. No automatic retry was made. Re-enable live requests to try again.")
    except httpx.TransportError:
        return finish("API_UNAVAILABLE", "Gemini connection failed. Re-enable live requests when ready.")
    except Exception as error:
        code = str(getattr(error, "code", ""))
        if code in {"408", "504"}:
            return finish("API_TIMEOUT", "Gemini or its gateway timed out. No automatic retry was made.")
        if code == "429":
            return finish("RATE_LIMIT", "Gemini rate limit reached.")
        if code in {"500", "502", "503"}:
            return finish("API_UNAVAILABLE", "Gemini is temporarily unavailable.")
        if code in {"401", "403"}:
            return finish("API_AUTH_ERROR", "Check Gemini credentials and permissions.")
        return finish("GENERATION_ERROR", f"SQL generation failed ({type(error).__name__}).")
    sql = generation["sql"]
    result.update(sql=sql, rag_examples=generation.get("rag_example_ids", []),
                  rag_similarity_scores=generation.get("rag_similarity_scores", []))
    for field in ("generation_time", "input_tokens", "output_tokens", "total_tokens",
                  "rag_retrieval_time", "rag_context_length", "prompt_length"):
        result[field] = generation.get(field)
    if sql.strip().upper() == "UNSUPPORTED_QUESTION":
        return finish("UNSUPPORTED", "This question cannot be answered safely using the available data.")
    try:
        notify("Validating SQL security…")
        valid, _ = validate_sql(sql)
    except Exception:
        return finish("VALIDATION_ERROR", "SQL validation could not be completed.")
    if not valid:
        return finish("VALIDATION_ERROR", "Generated SQL was blocked by the security validator.")
    try:
        notify("Executing validated SQL in MySQL…")
        actual = execute_sql(sql)
    except Exception as error:
        return finish("EXECUTION_ERROR", f"Database query failed ({type(error).__name__}).")
    result.update(data=actual["data"], row_count=int(actual["row_count"]),
                  truncated=bool(actual["truncated"]), execution_time=actual["execution_time"],
                  executed_sql=actual.get("executed_sql", sql))
    # Record only validated, successfully executed queries. Keep the original
    # candidate, not an executor-added display LIMIT, for future follow-ups.
    if use_memory:
        memory.add_turn(question, sql, result["row_count"])
    return finish("SUCCESS", "Results are limited; additional rows may exist." if result["truncated"]
                  else "Query executed successfully.")
