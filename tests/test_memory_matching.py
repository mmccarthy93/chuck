from unittest.mock import MagicMock, patch
from types import SimpleNamespace

from app.memory.matching import match_existing_memory


FAKE_FACTS = [
    {
        "key": "favorite_drink",
        "category": "personal",
        "value": "Diet Coke",
    },
    {
        "key": "preferred_test_beverage",
        "category": "preferences",
        "value": "Diet Coke",
    },
]


def test_recent_context_identifies_memory():
    llm = MagicMock()

    history = [
        {
            "role": "user",
            "content": "Remember my preferred test beverage is Diet Coke.",
        },
        {
            "role": "assistant",
            "content": "Saved your preferred test beverage.",
        },
    ]

    with patch(
        "app.memory.matching.get_cloud_facts",
        return_value=FAKE_FACTS,
    ):
        result = match_existing_memory(
            llm,
            "Actually, Coke Zero is my drink now.",
            conversation_history=history,
        )

    assert result == "preferred_test_beverage"

    # An explicit, unique context match should not need the LLM.
    llm.request.assert_not_called()


def test_ambiguous_request_can_return_none():
    llm = MagicMock()

    llm.request.return_value = SimpleNamespace(
        text='{"key": null}'
    )

    with patch(
        "app.memory.matching.get_cloud_facts",
        return_value=FAKE_FACTS,
    ):
        result = match_existing_memory(
            llm,
            "Actually, I prefer Coke Zero now.",
            conversation_history=[],
        )

    assert result is None
    llm.request.assert_called_once()


def test_invented_memory_key_is_rejected():
    llm = MagicMock()

    llm.request.return_value = SimpleNamespace(
        text='{"key": "imaginary_beverage"}'
    )

    with patch(
        "app.memory.matching.get_cloud_facts",
        return_value=FAKE_FACTS,
    ):
        result = match_existing_memory(
            llm,
            "Actually, Coke Zero is my favorite now.",
            conversation_history=[],
        )

    assert result is None