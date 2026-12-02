import json
from typing import Any


SUPPORTED_TYPES = {
    "string",
    "number",
    "boolean",
    "list",
    "object",
}


def serialize_memory(value: Any) -> tuple[str, str]:
    """Serialize a supported Python value for SQLite storage."""

    if isinstance(value, bool):
        value_type = "boolean"

    elif isinstance(value, str):
        value_type = "string"

    elif isinstance(value, (int, float)):
        value_type = "number"

    elif isinstance(value, list):
        value_type = "list"

    elif isinstance(value, dict):
        value_type = "object"

    else:
        raise TypeError(
            f"Unsupported memory value type: {type(value).__name__}"
        )

    if value_type == "number" and isinstance(value, float):
        if not (float("-inf") < value < float("inf")):
            raise ValueError("Memory numbers must be finite.")

    encoded = json.dumps(value, allow_nan=False)

    return encoded, value_type


def deserialize_memory(
    stored_value: str,
    value_type: str,
) -> Any:
    """Convert a stored JSON value back to its Python type."""

    if value_type not in SUPPORTED_TYPES:
        raise ValueError(f"Unsupported value type: {value_type}")

    return json.loads(stored_value)