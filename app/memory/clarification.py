import time
from threading import Lock

# Clarifications expire after five minutes.
CLARIFICATION_TTL = 300

_clarifications = {}
_lock = Lock()


def create_clarification(
    conversation_id: str,
    action: str,
    arguments: dict,
    candidate_keys: list[str],
):
    """Store an unresolved memory operation in temporary RAM."""

    with _lock:
        _clarifications[conversation_id] = {
            "action": action,
            "arguments": arguments.copy(),
            "candidate_keys": candidate_keys.copy(),
            "created_at": time.monotonic(),
        }


def get_clarification(conversation_id: str) -> dict | None:
    """Retrieve a clarification unless it has expired."""

    with _lock:
        clarification = _clarifications.get(conversation_id)

        if clarification is None:
            return None

        elapsed = time.monotonic() - clarification["created_at"]

        if elapsed >= CLARIFICATION_TTL:
            del _clarifications[conversation_id]
            return None

        return {
            **clarification,
            "arguments": clarification["arguments"].copy(),
            "candidate_keys": clarification["candidate_keys"].copy(),
        }


def clear_clarification(conversation_id: str):
    """Remove a completed or cancelled clarification."""

    with _lock:
        _clarifications.pop(conversation_id, None)