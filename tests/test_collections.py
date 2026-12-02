
import pytest

from app.memory import facts
from app.memory.collections import (
    add_to_collection,
    remove_from_collection,
)
from app.memory.typed import (
    get_typed_fact,
    save_typed_fact,
)


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    """Run collection tests against a temporary SQLite database."""

    test_db = tmp_path / "collections_test.db"

    monkeypatch.setattr(facts, "DB_PATH", test_db)
    facts.initialize_facts()

    return test_db


@pytest.fixture
def soda_collection(isolated_database):
    save_typed_fact(
        category="preferences",
        key="preferred_sodas",
        value=["Diet Coke", "Coke Zero"],
    )


def test_add_item(soda_collection):
    result = add_to_collection(
        "preferred_sodas",
        "Dr Pepper Zero",
    )

    assert result == [
        "Diet Coke",
        "Coke Zero",
        "Dr Pepper Zero",
    ]

    assert get_typed_fact("preferred_sodas") == result


def test_duplicate_item_not_added(soda_collection):
    result = add_to_collection(
        "preferred_sodas",
        "Diet Coke",
    )

    assert result == ["Diet Coke", "Coke Zero"]


def test_remove_item(soda_collection):
    result = remove_from_collection(
        "preferred_sodas",
        "Diet Coke",
    )

    assert result == ["Coke Zero"]
    assert get_typed_fact("preferred_sodas") == result


def test_remove_missing_item(soda_collection):
    with pytest.raises(ValueError):
        remove_from_collection(
            "preferred_sodas",
            "Sprite",
        )


def test_missing_collection(isolated_database):
    with pytest.raises(KeyError):
        add_to_collection(
            "nonexistent_collection",
            "Sprite",
        )


def test_non_list_memory(isolated_database):
    save_typed_fact(
        category="preferences",
        key="favorite_drink",
        value="Diet Coke",
    )

    with pytest.raises(TypeError):
        add_to_collection(
            "favorite_drink",
            "Sprite",
        )


@pytest.mark.parametrize(
    "privacy",
    ["local_only", "sensitive"],
)
def test_restricted_collection(isolated_database, privacy):
    save_typed_fact(
        category="preferences",
        key="private_collection",
        value=["Secret"],
        privacy=privacy,
    )

    with pytest.raises(PermissionError):
        add_to_collection(
            "private_collection",
            "Another item",
        )

    assert get_typed_fact("private_collection") == ["Secret"]
