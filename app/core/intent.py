import json

VALID_INTENTS = {
    "conversation",
    "memory_recall",
    "memory_save",
    "memory_update",
    "memory_delete",
}


def classify_intent(llm, message: str) -> dict:
    """Use an LLM to identify the user's intended action."""

    instructions = """
    You are an intent classifier for a personal AI assistant.

    Determine the user's intent.

    Available intents:
    - conversation: General conversation or questions.
    - memory_recall: Asking what information is stored in memory.
    - memory_save: Asking to remember new information.
    - memory_update: The user expresses a change, correction, or
    replacement of previously established information. This includes
    statements like "I prefer X now" or "Actually, X instead."
    Classify these as updates even if the previous value is not
    provided in the current message.
    - memory_delete: Asking to forget stored information.
    - Distinguish new information from changes to existing information.
    If the user indicates that a preference or fact has changed,
    choose memory_update rather than memory_save.

    Classify the meaning, not specific keywords.

    Important:
    - A statement of preference is not automatically a save command.
    - A question about a personal preference is not a write command.
    - A request to inspect all stored memories is memory_recall.
    - Do not execute any actions.
    - Return only valid JSON.

    Format:
    {"intent": "conversation"}
    """

    result = llm.request(
        messages=[
            {"role": "user", "content": message}
        ],
        instructions=instructions,
        tools=None,
    )

    try:
        data = json.loads(result.text)
        intent = data.get("intent", "conversation")

        if intent not in VALID_INTENTS:
            intent = "conversation"

    except (json.JSONDecodeError, TypeError, AttributeError):
        intent = "conversation"

    return {"intent": intent}