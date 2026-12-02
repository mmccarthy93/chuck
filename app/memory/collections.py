
from app.memory import facts
from app.memory.typed import get_typed_fact, save_typed_fact


def add_to_collection(key: str, item: str) -> list:
    """Append an item to an existing list memory."""

    record = facts.get_fact_record(key)

    if record is None:
        raise KeyError(f"Memory not found: {key}")

    if record["privacy"] not in facts.CLOUD_ALLOWED_LEVELS:
        raise PermissionError("Restricted memory cannot be modified.")

    collection = get_typed_fact(key)

    if not isinstance(collection, list):
        raise TypeError(f"Memory '{key}' is not a list.")

    if item in collection:
        return collection

    updated = collection + [item]

    save_typed_fact(
        category=record["category"],
        key=key,
        value=updated,
    )

    return updated


def remove_from_collection(key: str, item: str) -> list:
    """Remove an item from an existing list memory."""

    record = facts.get_fact_record(key)

    if record is None:
        raise KeyError(f"Memory not found: {key}")

    if record["privacy"] not in facts.CLOUD_ALLOWED_LEVELS:
        raise PermissionError("Restricted memory cannot be modified.")

    collection = get_typed_fact(key)

    if not isinstance(collection, list):
        raise TypeError(f"Memory '{key}' is not a list.")

    if item not in collection:
        raise ValueError(f"Item not found in collection: {item}")

    updated = collection.copy()
    updated.remove(item)

    save_typed_fact(
        category=record["category"],
        key=key,
        value=updated,
    )

    return updated
