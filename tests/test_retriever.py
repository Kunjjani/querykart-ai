
import unittest

from rag.vector_store import get_collection
from rag.retriever import retrieve_examples


class TestRetriever(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.collection = get_collection()

        if cls.collection.count() == 0:

            raise RuntimeError(
                "Collection is empty. "
                "Run python -m rag.ingest first."
            )

    def test_collection_count(self):

        self.assertEqual(
            self.collection.count(),
            15
        )

    def test_default_top_k(self):

        examples = retrieve_examples(
            "Show monthly sales."
        )

        self.assertEqual(
            len(examples),
            3
        )

    def test_custom_top_k(self):

        examples = retrieve_examples(
            "Show monthly sales.",
            top_k=5
        )

        self.assertEqual(
            len(examples),
            5
        )

    def test_top_k_exceeds_collection(self):

        examples = retrieve_examples(
            "Show monthly sales.",
            top_k=100
        )

        self.assertEqual(
            len(examples),
            15
        )

    def test_similarity_range(self):

        examples = retrieve_examples(
            "Find repeat customers."
        )

        for example in examples:

            self.assertGreaterEqual(
                example["similarity"],
                -1
            )

            self.assertLessEqual(
                example["similarity"],
                1
            )

    def test_similarity_order(self):

        examples = retrieve_examples(
            "Find repeat customers."
        )

        scores = [
            item["similarity"]
            for item in examples
        ]

        self.assertEqual(
            scores,
            sorted(scores, reverse=True)
        )

    def test_metadata(self):

        examples = retrieve_examples(
            "Show cancellation percentages."
        )

        required_fields = {
            "example_id",
            "question",
            "sql",
            "category",
            "difficulty",
            "tables",
            "similarity",
            "distance"
        }

        for example in examples:

            self.assertTrue(
                required_fields.issubset(
                    example.keys()
                )
            )

            self.assertIsInstance(
                example["tables"],
                list
            )

            self.assertTrue(
                example["sql"].strip()
            )

    def test_exact_question(self):

        stored = self.collection.get(
            ids=["RAG_E1"],
            include=["documents"]
        )

        question = stored["documents"][0]

        examples = retrieve_examples(
            question,
            top_k=1
        )

        self.assertEqual(
            examples[0]["example_id"],
            "RAG_E1"
        )

        self.assertGreater(
            examples[0]["similarity"],
            0.99
        )

    def test_semantic_retrieval(self):

        test_cases = [

            (
                "Show monthly order cancellation rates.",
                "RAG_E1"
            ),

            (
                "Find the seller generating the highest "
                "merchandise sales in each month.",
                "RAG_M2"
            ),

            (
                "Find orders using multiple payment methods.",
                "RAG_M4"
            ),

            (
                "Calculate conversion within 30 days "
                "of first customer purchase.",
                "RAG_H1"
            ),

            (
                "Classify customers as new, retained "
                "or reactivated.",
                "RAG_H4"
            ),

            (
                "Find the smallest group of sellers "
                "contributing 80 percent of sales.",
                "RAG_H5"
            )
        ]

        top1_hits = 0
        top3_hits = 0

        for question, expected_id in test_cases:

            examples = retrieve_examples(
                question,
                top_k=3
            )

            actual_ids = [
                item["example_id"]
                for item in examples
            ]

            if actual_ids[0] == expected_id:

                top1_hits += 1

            if expected_id in actual_ids:

                top3_hits += 1

            print(
                f"\nQuestion: {question}"
            )

            print(
                "Expected:", expected_id
            )

            print(
                "Retrieved:", actual_ids
            )

            print(
                "Scores:",
                [
                    round(
                        item["similarity"],
                        4
                    )
                    for item in examples
                ]
            )

        total = len(test_cases)

        print(
            f"\nTop-1 retrieval accuracy: "
            f"{top1_hits}/{total}"
        )

        print(
            f"Top-3 retrieval accuracy: "
            f"{top3_hits}/{total}"
        )

        self.assertEqual(
            top3_hits,
            total,
            "Some relevant examples were missed."
        )

    def test_similarity_threshold(self):

        threshold = 0.7

        examples = retrieve_examples(
            "Monthly cancellation rate",
            top_k=15,
            min_similarity=threshold
        )

        for example in examples:

            self.assertGreaterEqual(
                example["similarity"],
                threshold
            )

    def test_empty_question(self):

        with self.assertRaises(ValueError):

            retrieve_examples("")

    def test_invalid_top_k(self):

        with self.assertRaises(ValueError):

            retrieve_examples(
                "Monthly sales",
                top_k=0
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)
