import unittest
import numpy as np

from rag.embeddings import (
    get_embedding_model,
    generate_embedding,
    generate_embeddings,
    EMBEDDING_DIMENSION
)


class TestEmbeddings(unittest.TestCase):

    def test_embedding_dimension(self):

        embedding = generate_embedding(
            "How many orders were placed in 2018?"
        )

        self.assertEqual(
            len(embedding),
            EMBEDDING_DIMENSION
        )

        print(
            "Embedding dimensions:",
            len(embedding)
        )

    def test_normalization(self):

        embedding = generate_embedding(
            "Show monthly sales."
        )

        norm = np.linalg.norm(embedding)

        self.assertAlmostEqual(
            norm,
            1.0,
            places=5
        )

    def test_batch_embeddings(self):

        questions = [
            "Show monthly sales.",
            "Count delivered orders.",
            "Find repeat customers."
        ]

        embeddings = generate_embeddings(questions)

        self.assertEqual(len(embeddings), 3)

        for embedding in embeddings:

            self.assertEqual(
                len(embedding),
                EMBEDDING_DIMENSION
            )

    def test_semantic_similarity(self):

        questions = [
            "Which seller generated the highest sales?",
            "Who was the highest revenue-generating seller?",
            "How many orders were canceled?"
        ]

        embeddings = generate_embeddings(questions)

        similar_score = np.dot(
            embeddings[0],
            embeddings[1]
        )

        unrelated_score = np.dot(
            embeddings[0],
            embeddings[2]
        )

        print(
            f"Similar question score: "
            f"{similar_score:.4f}"
        )

        print(
            f"Unrelated question score: "
            f"{unrelated_score:.4f}"
        )

        self.assertGreater(
            similar_score,
            unrelated_score
        )

    def test_empty_question(self):

        with self.assertRaises(ValueError):

            generate_embedding("")

    def test_invalid_input(self):

        with self.assertRaises(ValueError):

            generate_embedding(None)

    def test_empty_batch(self):

        self.assertEqual(
            generate_embeddings([]),
            []
        )

    def test_model_caching(self):

        model1 = get_embedding_model()
        model2 = get_embedding_model()

        self.assertIs(model1, model2)


if __name__ == "__main__":

    unittest.main(verbosity=2)