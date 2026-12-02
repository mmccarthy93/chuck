import hashlib
import json
import math
import sqlite3
from pathlib import Path

from openai import OpenAI

from app.memory.facts import get_cloud_facts


EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_CACHE_DB = Path("embedding_cache.db")


def initialize_embedding_cache():
    """Create the embedding cache table if needed."""

    with sqlite3.connect(EMBEDDING_CACHE_DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS embeddings (
                cache_key TEXT PRIMARY KEY,
                model TEXT NOT NULL,
                vector TEXT NOT NULL
            )
        """)


def embed(text: str) -> tuple[float, ...]:
    """Retrieve a cached embedding or generate a new one."""

    initialize_embedding_cache()

    # Generate a unique cache key using the model and input text.
    cache_key = hashlib.sha256(
        f"{EMBEDDING_MODEL}:{text}".encode("utf-8")
    ).hexdigest()

    # Check SQLite for an existing embedding.
    with sqlite3.connect(EMBEDDING_CACHE_DB) as conn:
        row = conn.execute(
            "SELECT vector FROM embeddings WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()

    if row is not None:
        return tuple(json.loads(row[0]))

    # No cached embedding exists, so request one from OpenAI.
    client = OpenAI()

    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=text,
    )

    vector = tuple(response.data[0].embedding)

    # Store the embedding for future use.
    with sqlite3.connect(EMBEDDING_CACHE_DB) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO embeddings
                (cache_key, model, vector)
            VALUES (?, ?, ?)
            """,
            (
                cache_key,
                EMBEDDING_MODEL,
                json.dumps(vector),
            ),
        )

    return vector


def cosine_similarity(a, b) -> float:
    """Calculate cosine similarity between two embedding vectors."""

    numerator = sum(x * y for x, y in zip(a, b))

    magnitude_a = math.sqrt(sum(x * x for x in a))
    magnitude_b = math.sqrt(sum(y * y for y in b))

    if magnitude_a == 0 or magnitude_b == 0:
        return 0.0

    return numerator / (magnitude_a * magnitude_b)


def retrieve_semantic_memories(
    query: str,
    limit: int = 5,
    threshold: float = 0.35,
) -> list[dict]:
    """Retrieve relevant cloud-permitted memories by semantic similarity."""

    # Only retrieve facts permitted for cloud processing.
    facts = get_cloud_facts()

    if not facts:
        return []

    # Generate or retrieve the query embedding.
    query_vector = embed(query)

    scored = []

    for fact in facts:
        # Convert each stored fact into searchable natural language.
        memory_text = (
            f"{fact['category']}: "
            f"{fact['key'].replace('_', ' ')} "
            f"is {fact['value']}"
        )

        # Retrieve cached embedding or generate a new one.
        memory_vector = embed(memory_text)

        # Compare the query against the stored fact.
        score = cosine_similarity(
            query_vector,
            memory_vector,
        )

        if score >= threshold:
            scored.append((score, fact))

    # Highest similarity first.
    scored.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    # Return only the requested number of matching facts.
    return [
        fact
        for score, fact in scored[:limit]
    ]