import json


def filter_relevant_memories(
    llm,
    query: str,
    candidates: list[dict],
) -> list[dict]:
    """Filter semantic-search candidates using an LLM."""

    if not candidates:
        return []

    # Only send the information needed for relevance checking.
    candidate_data = [
        {
            "key": fact["key"],
            "category": fact["category"],
            "value": fact["value"],
        }
        for fact in candidates
    ]

    instructions = """
    You are a relevance filter for a personal AI assistant.

    Given a question and candidate memories, identify which
    memories are useful for answering the question.

    Rules:
    - Select only memories that directly help answer the question.
    - Related topics alone do not establish relevance.
    - Respect important distinctions such as alcoholic versus
      nonalcoholic beverages.
    - Never invent memories or keys.
    - If no memories are relevant, return an empty list.
    - Do not modify any memories.
    - Return valid JSON only.

    Response format:
    {"keys": ["existing_key_1", "existing_key_2"]}
    """

    result = llm.request(
        messages=[
            {
                "role": "user",
                "content": json.dumps({
                    "question": query,
                    "candidates": candidate_data,
                }),
            }
        ],
        instructions=instructions,
        tools=None,
    )

    try:
        data = json.loads(result.text)
        selected_keys = data.get("keys", [])

        if not isinstance(selected_keys, list):
            return []

    except (json.JSONDecodeError, TypeError, AttributeError):
        return []

    # Validate selections against supplied candidates.
    valid_keys = {
        fact["key"] for fact in candidates
    }

    selected_keys = {
        key for key in selected_keys
        if isinstance(key, str) and key in valid_keys
    }

    # Preserve the original candidate ordering.
    return [
        fact for fact in candidates
        if fact["key"] in selected_keys
    ]