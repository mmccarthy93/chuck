import json

from app.memory.facts import get_cloud_facts


def match_existing_memory(
    llm,
    message: str,
    conversation_history: list[dict] | None = None,
) -> str | None:
    """Find an existing cloud-permitted memory matching a correction."""

    facts = get_cloud_facts()

    if not facts:
        return None

    # Prefer memories explicitly referenced in recent conversation.
    history = (conversation_history or [])[-10:]

    recent_text = " ".join(
        str(item.get("content", ""))
        for item in history
        if item.get("role") in {"user", "assistant"}
    ).lower()

    explicitly_mentioned = [
        fact["key"]
        for fact in facts
        if fact["key"].replace("_", " ") in recent_text
    ]


    if len(explicitly_mentioned) == 1:
        return explicitly_mentioned[0]

    # Only expose cloud-permitted facts.
    candidates = [
        {
            "key": fact["key"],
            "category": fact["category"],
            "value": fact["value"],
        }
        for fact in facts
    ]

    instructions = """
    You are a memory-reference resolver for a personal AI assistant.

    Your task is to identify which existing stored memory the user
    is referring to when correcting or updating information.

    Use:
    1. The user's current message.
    2. Recent conversation history.
    3. The existing memory candidates.

    Rules:
    - Return ONLY a key that exists in the supplied candidates.
    - Prioritize explicit references in the current message.
    - Use recent conversation history to resolve ambiguous references.
    - Prefer a memory clearly established as the current topic.
    - Do not assume similar memories are interchangeable.
    - Two memories about the same subject can represent different facts.
    - If multiple candidates are plausible and context does not
    clearly distinguish them, return null.
    - If no candidate matches, return null.
    - Never guess merely to provide an answer.
    - Never invent a key.
    - Do not modify any memory.

    Examples:

    Current message: "Actually, Coke Zero is my drink now."
    Candidates: favorite_drink, preferred_test_beverage
    History: No relevant conversation.
    Response: {"key": null}

    Current message: "Actually, Coke Zero is my drink now."
    Candidates: favorite_drink, preferred_test_beverage
    History: User just discussed preferred_test_beverage.
    Response: {"key": "preferred_test_beverage"}

    Return valid JSON only:
    {"key": "existing_key"}
    or
    {"key": null}
    """

    result = llm.request(
        messages=[
            {
                "role": "user",
                "content": json.dumps({
                    "message": message,
                    "conversation_history": (conversation_history or [])[-10:],
                    "existing_memories": candidates,
                }),
            }
        ],
        instructions=instructions,
        tools=None,
    )

    try:
        data = json.loads(result.text)
        matched_key = data.get("key")
    except (json.JSONDecodeError, TypeError, AttributeError):
        return None

    # Never trust the model's response without validation.
    valid_keys = {fact["key"] for fact in candidates}

    if matched_key not in valid_keys:
        return None

    return matched_key