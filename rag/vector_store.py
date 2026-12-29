
from pathlib import Path
from functools import lru_cache

import chromadb

from rag.embeddings import (
    MODEL_NAME,
    EMBEDDING_DIMENSION
)


ROOT = Path(__file__).resolve().parent.parent

CHROMA_PATH = ROOT / ".querykart" / "chroma"

COLLECTION_NAME = "querykart_sql_examples"


@lru_cache(maxsize=1)
def get_chroma_client():
    """
    Initialize and reuse the persistent ChromaDB client.
    """

    CHROMA_PATH.mkdir(
        parents=True,
        exist_ok=True
    )

    client = chromadb.PersistentClient(
        path=str(CHROMA_PATH)
    )

    return client


def get_collection():
    """
    Create or retrieve the SQL examples collection.
    """

    client = get_chroma_client()

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,

        embedding_function=None,

        configuration={
            "hnsw": {
                "space": "cosine"
            }
        },

        metadata={
            "embedding_model": MODEL_NAME,
            "embedding_dimension": EMBEDDING_DIMENSION,
            "dataset_version": "v1"
        }
    )

    # Verify compatibility with existing embeddings.

    metadata = collection.metadata or {}

    if metadata.get("embedding_model") != MODEL_NAME:

        raise ValueError(
            "Collection embedding model mismatch."
        )

    if (
        metadata.get("embedding_dimension")
        != EMBEDDING_DIMENSION
    ):

        raise ValueError(
            "Collection embedding dimension mismatch."
        )

    space = collection.configuration.get(
        "hnsw", {}
    ).get("space")

    if space != "cosine":

        raise ValueError(
            "Collection distance metric mismatch."
        )

    return collection


def get_collection_info():
    """
    Return collection information for diagnostics.
    """

    collection = get_collection()

    return {
        "collection_name": collection.name,
        "document_count": collection.count(),
        "storage_path": str(CHROMA_PATH),
        "metadata": collection.metadata,
        "configuration": collection.configuration
    }


if __name__ == "__main__":

    info = get_collection_info()

    print("\nChromaDB Collection Information")

    for key, value in info.items():

        print(f"{key}: {value}")