import sqlite3
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.memory import semantic


@pytest.fixture
def cache_setup(tmp_path, monkeypatch):
    """Use a temporary SQLite cache and mocked OpenAI client."""

    test_db = tmp_path / "test_embeddings.db"

    monkeypatch.setattr(
        semantic,
        "EMBEDDING_CACHE_DB",
        test_db,
    )

    client = MagicMock()

    client.embeddings.create.return_value = SimpleNamespace(
        data=[
            SimpleNamespace(
                embedding=[0.1, 0.2, 0.3]
            )
        ]
    )

    with patch(
        "app.memory.semantic.OpenAI",
        return_value=client,
    ):
        yield client, test_db


def test_identical_text_uses_cache(cache_setup):
    client, _ = cache_setup

    first = semantic.embed("I like guitar.")
    second = semantic.embed("I like guitar.")

    assert first == second
    assert client.embeddings.create.call_count == 1


def test_changed_text_generates_new_embedding(cache_setup):
    client, _ = cache_setup

    semantic.embed("My favorite drink is Diet Coke.")
    semantic.embed("My favorite drink is Coke Zero.")

    assert client.embeddings.create.call_count == 2


def test_cache_persists_in_sqlite(cache_setup):
    client, test_db = cache_setup

    original = semantic.embed("My favorite instrument is guitar.")

    # Verify the entry is stored on disk.
    with sqlite3.connect(test_db) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM embeddings"
        ).fetchone()[0]

    assert count == 1

    # A subsequent lookup uses the database, not OpenAI.
    cached = semantic.embed("My favorite instrument is guitar.")

    assert cached == original
    assert client.embeddings.create.call_count == 1