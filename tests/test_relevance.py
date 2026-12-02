from types import SimpleNamespace
from unittest.mock import MagicMock

from app.memory.relevance import filter_relevant_memories


CANDIDATES = [
    {
        "key": "favorite_cocktail",
        "category": "preferences",
        "value": "a Southside",
    },
    {
        "key": "favorite_drink",
        "category": "personal",
        "value": "Coke Zero",
    },
    {
        "key": "preferred_test_beverage",
        "category": "preferences",
        "value": "Diet Coke",
    },
]


def make_llm(response):
    llm = MagicMock()
    llm.request.return_value = SimpleNamespace(text=response)
    return llm


def test_filters_irrelevant_memories():
    llm = make_llm('{"keys": ["favorite_cocktail"]}')

    result = filter_relevant_memories(
        llm,
        "What alcoholic drinks do I enjoy?",
        CANDIDATES,
    )

    assert [fact["key"] for fact in result] == [
        "favorite_cocktail"
    ]


def test_rejects_invented_keys():
    llm = make_llm(
        '{"keys": ["favorite_cocktail", "invented_memory"]}'
    )

    result = filter_relevant_memories(
        llm,
        "What cocktails do I like?",
        CANDIDATES,
    )

    assert [fact["key"] for fact in result] == [
        "favorite_cocktail"
    ]


def test_invalid_response_returns_empty():
    llm = make_llm("Not valid JSON")

    result = filter_relevant_memories(
        llm,
        "What do I like?",
        CANDIDATES,
    )

    assert result == []


def test_empty_candidates_skip_llm():
    llm = MagicMock()

    result = filter_relevant_memories(
        llm,
        "What do I like?",
        [],
    )

    assert result == []
    llm.request.assert_not_called()


def test_preserves_candidate_order():
    llm = make_llm(
        '{"keys": ["preferred_test_beverage", "favorite_drink"]}'
    )

    result = filter_relevant_memories(
        llm,
        "What soda do I like?",
        CANDIDATES,
    )

    assert [fact["key"] for fact in result] == [
        "favorite_drink",
        "preferred_test_beverage",
    ]