
import json
import time

from pathlib import Path

from rag.embeddings import generate_embeddings
from rag.vector_store import get_collection


ROOT = Path(__file__).resolve().parent.parent

EXAMPLES_PATH = (
    ROOT / "knowledge" / "rag_examples.json"
)


def load_examples():
    """
    Load and validate RAG question-SQL examples.
    """

    with EXAMPLES_PATH.open(
        "r",
        encoding="utf-8"
    ) as file:

        examples = json.load(file)

    if not isinstance(examples, list):

        raise ValueError(
            "RAG dataset must contain a list."
        )

    if not examples:

        raise ValueError(
            "RAG dataset is empty."
        )

    required_fields = {
        "example_id",
        "question",
        "sql",
        "category",
        "difficulty",
        "tables"
    }

    example_ids = set()

    for example in examples:

        missing = required_fields - example.keys()

        if missing:

            raise ValueError(
                f"Missing fields: {missing}"
            )

        example_id = example["example_id"]

        if example_id in example_ids:

            raise ValueError(
                f"Duplicate example ID: {example_id}"
            )

        example_ids.add(example_id)

        for field in (
            "example_id",
            "question",
            "sql",
            "category",
            "difficulty"
        ):

            value = example[field]

            if (
                not isinstance(value, str)
                or not value.strip()
            ):

                raise ValueError(
                    f"Invalid {field}: {example_id}"
                )

        if (
            not isinstance(example["tables"], list)
            or not all(
                isinstance(table, str)
                for table in example["tables"]
            )
        ):

            raise ValueError(
                f"Invalid tables: {example_id}"
            )

    return examples


def ingest_examples():
    """
    Embed and store RAG examples in ChromaDB.
    """

    start_time = time.perf_counter()

    examples = load_examples()

    print(
        f"\nLoaded {len(examples)} RAG examples."
    )

    collection = get_collection()

    print(
        "Existing documents:",
        collection.count()
    )

    ids = []
    documents = []
    metadatas = []

    for example in examples:

        ids.append(
            example["example_id"]
        )

        documents.append(
            example["question"]
        )

        metadatas.append({

            "sql": example["sql"],

            "category": example["category"],

            "difficulty": example["difficulty"],

            "tables": json.dumps(
                example["tables"]
            ),

            "business_rules": json.dumps(
                example.get(
                    "business_rules", []
                )
            )
        })

    print(
        "\nGenerating local embeddings...",
        flush=True
    )

    embedding_start = time.perf_counter()

    embeddings = generate_embeddings(
        documents
    )

    embedding_time = (
        time.perf_counter() - embedding_start
    )

    print(
        f"Generated {len(embeddings)} embeddings "
        f"in {embedding_time:.3f} seconds."
    )

    print(
        "\nStoring examples in ChromaDB...",
        flush=True
    )

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas
    )

    stored = collection.get(ids=ids)

    if set(stored["ids"]) != set(ids):

        raise RuntimeError(
            "Stored example verification failed."
        )

    total_time = (
        time.perf_counter() - start_time
    )

    print("\nIngestion completed successfully.")

    print(
        "Examples ingested:",
        len(ids)
    )

    print(
        "Total documents in collection:",
        collection.count()
    )

    print(
        f"Total ingestion time: "
        f"{total_time:.3f} seconds"
    )

    return collection.count()


if __name__ == "__main__":

    ingest_examples()
