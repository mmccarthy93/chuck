
import sqlite3

from app.memory import facts
from app.memory.database import database_connection
from app.memory.serialization import deserialize_memory, serialize_memory
from datetime import datetime, timezone


def get_typed_fact(key: str):
    """Retrieve a memory using its original Python data type."""

    with database_connection(facts.DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        row = conn.execute(
            """
            SELECT value, value_type
            FROM facts
            WHERE key = ?
            """,
            (key,),
        ).fetchone()

    if row is None:
        return None

    # Existing memories were stored as plain text.
    if row["value_type"] == "legacy_string":
        return row["value"]

    # New memories use JSON serialization.
    return deserialize_memory(
        row["value"],
        row["value_type"],
    )



def save_typed_fact(
    category: str,
    key: str,
    value,
    privacy: str = "personal",
):
    """Save a structured memory while preserving existing privacy."""

    if privacy not in facts.PRIVACY_LEVELS:
        raise ValueError(f"Invalid privacy level: {privacy}")

    # Convert Python data into JSON and identify its type.
    encoded_value, value_type = serialize_memory(value)

    now = datetime.now(timezone.utc).isoformat()

    with database_connection(facts.DB_PATH) as conn:
        # Check whether this memory already exists.
        existing = conn.execute(
            "SELECT privacy FROM facts WHERE key = ?",
            (key,),
        ).fetchone()

        if existing:
            # Do not allow this cloud-oriented write path to
            # modify restricted memories.
            if existing[0] in {"local_only", "sensitive"}:
                raise PermissionError(
                    "Restricted memories cannot be updated here."
                )

            # Update the value without changing its privacy.
            conn.execute(
                """
                UPDATE facts
                SET category = ?,
                    value = ?,
                    value_type = ?,
                    updated_at = ?
                WHERE key = ?
                """,
                (category, encoded_value, value_type, now, key),
            )

        else:
            conn.execute(
                """
                INSERT INTO facts (
                    category, key, value, value_type,
                    privacy, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    category, key, encoded_value, value_type,
                    privacy, now, now,
                ),
            )