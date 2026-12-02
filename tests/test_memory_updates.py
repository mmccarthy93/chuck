from unittest.mock import patch, MagicMock

from app.core.orchestrator import ChuckOrchestrator
from app.core.schemas import ToolCall, LLMResult


def make_chuck():
    return ChuckOrchestrator(MagicMock())


def make_update_call():
    return ToolCall(
        id="test_update",
        name="remember_fact",
        arguments={
            "category": "preferences",
            "key": "favorite_drink",
            "value": "Coke Zero",
        },
    )


def run_update(existing_record, matched_key="preferred_beverage"):   
    chuck = make_chuck()

    llm_result = LLMResult(
        text="",
        tool_calls=[make_update_call()],
        continuation=[],
    )

    with (
        patch(
            "app.core.orchestrator.retrieve_semantic_memories",
            return_value=[],
        ),
        patch(
            "app.core.orchestrator.filter_relevant_memories",
            return_value=[],
        ),
        patch(
            "app.core.orchestrator.classify_intent",
            return_value={"intent": "memory_update"},
        ),
        patch(
            "app.core.orchestrator.match_existing_memory",
            return_value=matched_key,
        ) as matcher,
        patch(
            "app.core.orchestrator.get_fact_record",
            return_value=existing_record,
        ),
        patch.object(
            chuck.llm,
            "request",
            return_value=llm_result,
        ),
        patch.object(
            chuck,
            "handle_tool_proposal",
            return_value="Update processed",
        ) as proposal,
    ):
        response = chuck.run_tool_cycle(
            conversation_id="test-session",
            message="Actually, I prefer Coke Zero now.",
        )

    return response, proposal, matcher


def test_existing_memory_can_be_updated():
    response, proposal, matcher = run_update({
        "key": "preferred_beverage",
        "category": "preferences",
        "value": "Diet Coke",
        "privacy": "personal",
    })

    assert response == "Update processed"
    proposal.assert_called_once()
    assert matcher.call_args.kwargs["conversation_history"] == []


def test_nonexistent_memory_update_is_rejected():
    response, proposal, _ = run_update(
        existing_record=None,
        matched_key=None,
    )

    assert "not sure which memory you want to update" in response
    proposal.assert_not_called()


def test_restricted_memory_update_is_rejected():
    response, proposal, _ = run_update({
        "key": "preferred_beverage",
        "category": "preferences",
        "value": "Diet Coke",
        "privacy": "local_only",
    })

    assert "restricted" in response.lower()
    proposal.assert_not_called()


def test_update_uses_matched_key_not_proposed_key():
    response, proposal, _ = run_update({
        "key": "preferred_beverage",
        "category": "preferences",
        "value": "Diet Coke",
        "privacy": "personal",
    })

    assert response == "Update processed"

    call = proposal.call_args.kwargs["tool_call"]

    assert call.arguments["key"] == "preferred_beverage"
    assert call.arguments["value"] == "Coke Zero"
    assert call.arguments["category"] == "preferences"

    # The original LLM proposal used "favorite_drink".
    assert call.arguments["key"] != "favorite_drink"