
import time
import json

from rag.retriever import retrieve_examples


DEFAULT_TOP_K = 3
DEFAULT_MIN_SIMILARITY = 0.50
DEFAULT_MAX_CONTEXT_CHARS = 6000


def build_rag_context(
    user_question,
    top_k=DEFAULT_TOP_K,
    min_similarity=DEFAULT_MIN_SIMILARITY,
    max_context_chars=DEFAULT_MAX_CONTEXT_CHARS
):
    """
    Retrieve relevant SQL examples and prepare
    structured context for the SQL generation prompt.
    """

    if (
        not isinstance(max_context_chars, int)
        or isinstance(max_context_chars, bool)
        or max_context_chars <= 0
    ):
        raise ValueError(
            "max_context_chars must be a positive integer."
        )

    start_time = time.perf_counter()

    retrieved = retrieve_examples(
        user_question,
        top_k=top_k,
        min_similarity=min_similarity
    )

    selected = []
    context = ""
    skipped_ids = []

    for example in retrieved:

        entry = {
            "example_id": example["example_id"],
            "reference_question": example["question"],
            "reference_sql": example["sql"],
            "business_rules": example.get(
                "business_rules", []
            )
        }

        candidate = json.dumps(
            selected + [entry],
            ensure_ascii=False,
            indent=2
        )

        # Never truncate an SQL example midway.
        if len(candidate) > max_context_chars:

            skipped_ids.append(
                example["example_id"]
            )

            continue

        selected.append(entry)
        context = candidate

    selected_ids = {
        item["example_id"]
        for item in selected
    }

    selected_examples = [
        {
            "example_id": example["example_id"],
            "similarity": example["similarity"]
        }
        for example in retrieved
        if example["example_id"] in selected_ids
    ]

    return {
        "context": context,

        "retrieved_count": len(retrieved),

        "selected_count": len(selected),

        "selected_examples": selected_examples,

        "skipped_ids": skipped_ids,

        "context_length": len(context),

        "retrieval_time": round(
            time.perf_counter() - start_time,
            3
        ),

        "top_k": top_k,

        "min_similarity": min_similarity
    }


if __name__ == "__main__":

    question = input(
        "Enter your business question: "
    )

    result = build_rag_context(question)

    print("\nRAG Retrieval Statistics")

    for key, value in result.items():

        if key != "context":
            print(f"{key}: {value}")

    print("\nGenerated RAG Context:")

    print(
        result["context"]
        or "No relevant SQL examples found."
    )
