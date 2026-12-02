
import pytest

from app.core.schemas import ToolCall
from app.core.tool_dispatcher import ToolDispatcher
from app.memory import facts
from app.memory.typed import save_typed_fact, get_typed_fact


@pytest.fixture
def database(tmp_path, monkeypatch):
    monkeypatch.setattr(
        facts,
        "DB_PATH",
        tmp_path / "dispatcher_test.db",
    )
    facts.initialize_facts()

    save_typed_fact(
        category="preferences",
        key="preferred_sodas",
        value=["Diet Coke", "Coke Zero"],
    )


@pytest.mark.parametrize(
    "action",
    ["add_collection_item", "remove_collection_item"],
)
def test_collection_tools_only_propose(database, action):
    dispatcher = ToolDispatcher()

    tool_call = ToolCall(
        id="test_collection_proposal",
        name=action,
        arguments={
            "key": "preferred_sodas",
            "item": "Diet Coke",
        },
    )

    result = dispatcher.execute(
        tool_call,
        user_message="Update my soda collection.",
    )

    assert result["success"] is True
    assert result["status"] == "proposed"
    assert result["requires_confirmation"] is True

    # The proposal must not change the saved memory.
    assert get_typed_fact("preferred_sodas") == [
        "Diet Coke",
        "Coke Zero",
    ]


def test_collection_missing(database):
    dispatcher = ToolDispatcher()

    result = dispatcher.execute(
        ToolCall(
            id="test_collection_proposal",
            name="add_collection_item",
            arguments={
                "key": "missing_collection",
                "item": "Sprite",
            },
        ),
        user_message="Add Sprite.",
    )

    assert result["success"] is False
    assert result["error"] == "Collection not found."


def test_collection_rejects_invalid_arguments(database):
    dispatcher = ToolDispatcher()

    result = dispatcher.execute(
        ToolCall(
            id="test_collection_proposal",
            name="add_collection_item",
            arguments={
                "key": "preferred_sodas",
                "item": 123,
            },
        ),
        user_message="Add an item.",
    )

    assert result["success"] is False
