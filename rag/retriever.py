
import json
import time

from rag.embeddings import generate_embedding
from rag.vector_store import get_collection


DEFAULT_TOP_K = 3


def retrieve_examples(
    user_question,
    top_k=DEFAULT_TOP_K,
    min_similarity=None
):
    """
    Retrieve semantically similar question-SQL pairs.

    min_similarity=None disables threshold filtering.
    """

    if (
        not isinstance(user_question, str)
        or not user_question.strip()
    ):

        raise ValueError(
            "Question must be a non-empty string."
        )

    if (
        not isinstance(top_k, int)
        or isinstance(top_k, bool)
        or top_k <= 0
    ):

        raise ValueError(
            "top_k must be a positive integer."
        )

    if min_similarity is not None:

        if not -1 <= min_similarity <= 1:

            raise ValueError(
                "Similarity must be between -1 and 1."
            )

    collection = get_collection()

    document_count = collection.count()

    if document_count == 0:

        return []

    top_k = min(
        top_k,
        document_count
    )

    question_embedding = generate_embedding(
        user_question
    )

    results = collection.query(

        query_embeddings=[
            question_embedding
        ],

        n_results=top_k,

        include=[
            "documents",
            "metadatas",
            "distances"
        ]
    )

    retrieved_examples = []

    for index, example_id in enumerate(
        results["ids"][0]
    ):

        distance = float(
            results["distances"][0][index]
        )

        similarity = max(
            -1.0,
            min(1.0, 1.0 - distance)
        )

        if (
            min_similarity is not None
            and similarity < min_similarity
        ):

            continue

        metadata = (
            results["metadatas"][0][index]
        )

        retrieved_examples.append({

            "example_id": example_id,

            "question":
                results["documents"][0][index],

            "sql": metadata["sql"],

            "category": metadata["category"],

            "difficulty": metadata["difficulty"],

            "tables": json.loads(
                metadata["tables"]
            ),

            "business_rules": json.loads(
                metadata.get(
                    "business_rules", "[]"
                )
            ),

            "distance": distance,

            "similarity": similarity
        })

    return sorted(
        retrieved_examples,
        key=lambda item: (
            -item["similarity"],
            item["example_id"]
        )
    )


def print_retrieved_examples(examples):
    """
    Display retrieved examples for manual testing.
    """

    if not examples:

        print("No relevant examples found.")

        return

    for rank, example in enumerate(
        examples,
        start=1
    ):

        print("\n" + "=" * 60)

        print("Rank:", rank)

        print(
            "Example ID:",
            example["example_id"]
        )

        print(
            f"Similarity: "
            f"{example['similarity']:.4f}"
        )

        print(
            "Category:",
            example["category"]
        )

        print(
            "\nQuestion:",
            example["question"]
        )

        print(
            "\nReference SQL:\n",
            example["sql"]
        )


if __name__ == "__main__":

    question = input(
        "Enter your business question: "
    )

    start_time = time.perf_counter()

    examples = retrieve_examples(question)

    print_retrieved_examples(examples)

    elapsed_time = (
        time.perf_counter() - start_time
    )

    print(
        f"\nTotal retrieval time: "
        f"{elapsed_time:.3f} seconds"
    )
