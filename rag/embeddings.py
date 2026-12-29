from functools import lru_cache

from sentence_transformers import SentenceTransformer


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384


@lru_cache(maxsize=1)
def get_embedding_model():
    """
    Load the embedding model once per Python process.
    Subsequent calls reuse the loaded model.
    """

    print("Loading local embedding model...", flush=True)

    model = SentenceTransformer(
        MODEL_NAME,
        device="cpu"
    )

    print("Embedding model loaded successfully.")

    return model


def generate_embedding(text):
    """
    Generate an embedding for a single text.
    """

    if not isinstance(text, str):
        raise ValueError("Input must be a string.")

    if not text.strip():
        raise ValueError("Input text cannot be empty.")

    model = get_embedding_model()

    embedding = model.encode(
        text.strip(),
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False
    )

    if len(embedding) != EMBEDDING_DIMENSION:
        raise ValueError(
            f"Unexpected embedding dimension: "
            f"{len(embedding)}"
        )

    return embedding.tolist()


def generate_embeddings(texts):
    """
    Generate embeddings for multiple texts in a batch.
    """

    if not isinstance(texts, list):
        raise ValueError("Input must be a list.")

    if not texts:
        return []

    if any(
        not isinstance(text, str) or not text.strip()
        for text in texts
    ):
        raise ValueError(
            "All inputs must be non-empty strings."
        )

    model = get_embedding_model()

    embeddings = model.encode(
        [text.strip() for text in texts],
        batch_size=16,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False
    )

    if embeddings.shape != (
        len(texts),
        EMBEDDING_DIMENSION
    ):
        raise ValueError(
            f"Unexpected embedding shape: "
            f"{embeddings.shape}"
        )

    return embeddings.tolist()