
from rag.retriever import retrieve_examples


TEST_CASES = [
    ("Monthly order cancellation percentage", "RAG_E1"),
    ("Orders without approval dates", "RAG_E2"),
    ("Sellers who sold at least 100 items", "RAG_E3"),
    ("Payment amount by payment method", "RAG_E4"),
    ("Average monthly delivery duration", "RAG_E5"),

    ("States with higher than average order value", "RAG_M1"),
    ("Highest revenue generating seller each month", "RAG_M2"),
    ("States with zero delivered orders in August", "RAG_M3"),
    ("Orders using multiple payment methods", "RAG_M4"),
    ("First and most recent order for each customer", "RAG_M5"),

    ("Customer conversion within 30 days of first purchase", "RAG_H1"),
    ("Consecutive months of falling sales", "RAG_H2"),
    ("Reconcile order amounts against payments", "RAG_H3"),
    ("Classify customers as new retained and reactivated", "RAG_H4"),
    ("Sellers contributing 80 percent of monthly revenue", "RAG_H5"),

    # Business questions without a direct example
    ("Show total orders in January 2018", None),
    ("Calculate total freight charges by state", None),
    ("Show year on year sales growth", None),
    ("Calculate customer lifetime value", None),

    # Unrelated or unsupported questions
    ("What is the weather tomorrow?", None),
    ("Who won the football match?", None),
    ("Write a poem about Mumbai", None),
    ("Show employee salaries by department", None),
    ("Delete all canceled orders", None)
]


THRESHOLDS = [
    0.30,
    0.40,
    0.50,
    0.55,
    0.60,
    0.65,
    0.70,
    0.75,
    0.80
]


def analyze_retrieval():

    results = []

    for question, expected_id in TEST_CASES:

        examples = retrieve_examples(
            question,
            top_k=3,
            min_similarity=None
        )

        results.append({
            "question": question,
            "expected_id": expected_id,
            "examples": examples
        })

        print("\n" + "=" * 70)
        print("Question:", question)
        print("Expected:", expected_id)

        for rank, example in enumerate(examples, 1):

            print(
                f"Rank {rank}: "
                f"{example['example_id']} | "
                f"Similarity: "
                f"{example['similarity']:.4f}"
            )

    labeled = [
        result for result in results
        if result["expected_id"] is not None
    ]

    top1_hits = sum(
        bool(result["examples"])
        and result["examples"][0]["example_id"]
        == result["expected_id"]
        for result in labeled
    )

    top3_hits = sum(
        any(
            example["example_id"] == result["expected_id"]
            for example in result["examples"]
        )
        for result in labeled
    )

    print("\n" + "=" * 70)
    print("RETRIEVAL PERFORMANCE")
    print("=" * 70)

    print(
        f"Top-1 accuracy: "
        f"{top1_hits}/{len(labeled)}"
    )

    print(
        f"Top-3 accuracy: "
        f"{top3_hits}/{len(labeled)}"
    )

    print("\nTHRESHOLD ANALYSIS")

    print(
        f"{'Threshold':<12}"
        f"{'Relevant hits':<18}"
        f"{'Avg examples':<16}"
        f"{'Unrelated hits':<18}"
    )

    for threshold in THRESHOLDS:

        relevant_hits = 0
        total_examples = 0
        unrelated_hits = 0

        for index, result in enumerate(results):

            filtered = [
                example
                for example in result["examples"]
                if example["similarity"] >= threshold
            ]

            total_examples += len(filtered)

            if result["expected_id"] is not None:

                if any(
                    example["example_id"]
                    == result["expected_id"]
                    for example in filtered
                ):

                    relevant_hits += 1

            elif index >= len(TEST_CASES) - 5:

                if filtered:

                    unrelated_hits += 1

        average_examples = (
            total_examples / len(results)
        )

        print(
            f"{threshold:<12.2f}"
            f"{relevant_hits}/{len(labeled):<15}"
            f"{average_examples:<16.2f}"
            f"{unrelated_hits}/5"
        )


if __name__ == "__main__":

    analyze_retrieval()
