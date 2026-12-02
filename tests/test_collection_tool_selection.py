
from unittest.mock import Mock, patch

from app.core.orchestrator import ChuckOrchestrator
from app.core.schemas import LLMResult, ToolCall


def test_removal_tool_available_for_memory_update():
    llm = Mock()

    llm.request.return_value = LLMResult(
        text="",
        tool_calls=[],
        continuation=None,
    )

    orchestrator = ChuckOrchestrator(llm=llm)

    with (
        patch(
            "app.core.orchestrator.classify_intent",
            return_value={"intent": "memory_update"},
        ),
        patch(
            "app.core.orchestrator.retrieve_semantic_memories",
            return_value=[],
        ),
        patch(
            "app.core.orchestrator.filter_relevant_memories",
            return_value=[],
        ),
    ):
        orchestrator.run_tool_cycle(
            conversation_id="test_collection_selection",
            message="Remove Pretzels from my snack collection.",
        )

    tools = llm.request.call_args.kwargs["tools"]
    names = {tool["name"] for tool in tools}

    assert "remove_collection_item" in names
    assert "add_collection_item" in names
