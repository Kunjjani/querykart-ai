import os,time,json,re
from dotenv import load_dotenv
from google import genai
from google.genai import types
from llm.prompts import build_sql_prompt
from llm.rate_limiter import RateLimiter, DAILY_BUDGET


load_dotenv()


class RAGContextError(RuntimeError):
    """Local RAG preparation failed before any generation request."""

def build_retrieval_question(question, conversation_context=""):
    """Conservative heuristic: enrich only apparent follow-ups, not new topics."""
    if not conversation_context:
        return question
    history = json.loads(conversation_context)
    if not isinstance(history, list) or not all(
        isinstance(turn, dict) and isinstance(turn.get("previous_question"), str)
        for turn in history
    ):
        raise ValueError("Invalid conversation context.")
    follow_up = re.match(
        r"^(?:what about\b|how about\b|and\b|only\b|instead\b|include\b|exclude\b|"
        r"show (?:it|them|that|the same)\b|break (?:it|that)\b|"
        r"(?:for|in) (?:19|20)\d{2}\b)", question.strip(), re.I
    )
    if not follow_up or not history:
        return question
    # Retain the nearest independent question and intervening follow-ups.
    # Use questions, not raw SQL, in the embedding input.
    prior = [turn["previous_question"] for turn in history]
    return "Previous questions: " + " | ".join(prior[-3:]) + " | Current question: " + question


def generate_sql(
    user_question,
    return_metadata=False,
    *, use_rag=False, conversation_context="", progress=None
):

    start_time = time.perf_counter()
    notify = progress or (lambda message: None)

    if not isinstance(user_question, str):
        raise ValueError("Question must be a string.")

    if not user_question.strip():
        raise ValueError("User question cannot be empty.")

    if not isinstance(conversation_context, str):
        raise ValueError("Conversation context must be a string.")
    if len(conversation_context) > 8000:
        raise ValueError("Conversation context exceeds 8000 characters.")

    api_key = os.getenv("GEMINI_API_KEY")
    model_name = os.getenv("GEMINI_MODEL")

    if not api_key:
        raise ValueError("Gemini API key not found.")

    if not model_name:
        raise ValueError("Gemini model not configured.")

    print(
        "\n[1/4] Initializing Gemini client...",
        flush=True
    )

    timeout_ms = int(os.getenv("GEMINI_HTTP_TIMEOUT_MS", "30000"))
    if timeout_ms <= 0:
        raise ValueError("GEMINI_HTTP_TIMEOUT_MS must be positive.")
    notify("Initializing Gemini client…")
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=timeout_ms,
            retry_options=types.HttpRetryOptions(attempts=1)
        )
    )

    try:

        print("Model:", model_name)

        # Build prompt

        print(
            "\n[2/4] Building SQL prompt...",
            flush=True
        )

        notify("Preparing schema, conversation and RAG context…")
        prompt_start = time.perf_counter()

        retrieval_question = build_retrieval_question(
            user_question, conversation_context
        )
        rag_result = None
        if use_rag:
            try:
                # Lazy import keeps baseline usable without RAG dependencies.
                from rag.context_builder import build_rag_context
                rag_result = build_rag_context(retrieval_question)
            except Exception as error:
                raise RAGContextError(
                    f"RAG preparation failed: {type(error).__name__}"
                ) from error

        context = rag_result["context"] if rag_result else ""
        prompt_kwargs = {}
        if context:
            prompt_kwargs["rag_context"] = context
        if conversation_context:
            prompt_kwargs["conversation_context"] = conversation_context
        prompt = build_sql_prompt(user_question, **prompt_kwargs)

        prompt_time = (
            time.perf_counter() - prompt_start
        )

        print(
            f"Prompt generated in "
            f"{prompt_time:.2f} seconds"
        )

        print(
            f"Prompt length: {len(prompt)} characters"
        )

        # Generate SQL

        print(
            "\n[3/4] Sending request to Gemini...",
            flush=True
        )

        notify("Waiting for shared request budget…")
        used = RateLimiter().reserve()
        print(f"Local daily request budget: {used}/{DAILY_BUDGET}", flush=True)
        api_start = time.perf_counter()

        notify("Waiting for Gemini response…")
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.1
                )
            )
        except Exception as error:
            print(f"[FAILED] Gemini request after {time.perf_counter()-api_start:.2f}s: "
                  f"{type(error).__name__}, code={getattr(error, 'code', None)}", flush=True)
            raise

        api_time = time.perf_counter() - api_start

        print(
            f"Gemini responded in "
            f"{api_time:.2f} seconds"
        )

        print(
            "\n[4/4] Processing response...",
            flush=True
        )

        notify("Processing generated SQL…")
        if not response.text:
            raise ValueError(
                "Gemini returned an empty response."
            )

        generated_sql = response.text.strip()

        # Remove markdown fences if present

        lines = generated_sql.splitlines()

        if (
            len(lines) >= 2
            and lines[0].strip().lower()
                in {"```", "```sql", "```mysql"}
            and lines[-1].strip() == "```"
        ):
            generated_sql = "\n".join(
                lines[1:-1]
            ).strip()

        if not generated_sql:
            raise ValueError(
                "Gemini returned an empty SQL response."
            )

        # Capture token consumption

        usage = getattr(
            response,
            "usage_metadata",
            None
        )

        input_tokens = getattr(
            usage,
            "prompt_token_count",
            None
        )

        output_tokens = getattr(
            usage,
            "candidates_token_count",
            None
        )

        thinking_tokens = getattr(
            usage,
            "thoughts_token_count",
            None
        )

        total_tokens = getattr(
            usage,
            "total_token_count",
            None
        )

        cached_tokens = getattr(
            usage,
            "cached_content_token_count",
            None
        )

        generation_time = (
            time.perf_counter() - start_time
        )

        metadata = {

            "sql": generated_sql,

            "model": model_name,

            "model_version": getattr(
                response,
                "model_version",
                None
            ),

            "prompt_length": len(prompt),

            "prompt_time": round(
                prompt_time, 3
            ),

            "api_time": round(
                api_time, 3
            ),

            "generation_time": round(
                generation_time, 3
            ),

            "input_tokens": input_tokens,

            "output_tokens": output_tokens,

            "thinking_tokens": thinking_tokens,

            "cached_tokens": cached_tokens,

            "total_tokens": total_tokens,
            "conversation_context_length": len(conversation_context),
            "rag_retrieval_question": retrieval_question if use_rag else None,
            "rag_enabled": use_rag,
            "rag_retrieved_count": rag_result["retrieved_count"] if rag_result else 0,
            "rag_selected_count": rag_result["selected_count"] if rag_result else 0,
            "rag_example_ids": [e["example_id"] for e in rag_result["selected_examples"]] if rag_result else [],
            "rag_similarity_scores": [e["similarity"] for e in rag_result["selected_examples"]] if rag_result else [],
            "rag_retrieval_time": rag_result["retrieval_time"] if rag_result else 0.0,
            "rag_context_length": len(context),
            "rag_min_similarity": rag_result["min_similarity"] if rag_result else None,
            "rag_top_k": rag_result["top_k"] if rag_result else None
        }

        print("\nToken Usage:")

        print("Input tokens:", input_tokens)
        print("Output tokens:", output_tokens)
        print("Thinking tokens:", thinking_tokens)
        print("Cached tokens:", cached_tokens)
        print("Total tokens:", total_tokens)

        print(
            f"\nTotal generation time: "
            f"{generation_time:.2f} seconds"
        )

        # Preserve backward compatibility

        if return_metadata:
            return metadata

        return generated_sql

    finally:

        client.close()
