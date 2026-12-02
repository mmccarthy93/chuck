
from app.core.schemas import ToolCall
from app.memory.executor import execute_memory_tool
from app.memory.authorization import is_explicit_memory_recall
from app.memory.facts import get_fact_record


class ToolDispatcher:
    """Validate and execute approved CHUCK tool calls."""

    def execute(
        self,
        tool_call: ToolCall,
        user_message: str,
        allow_memory_recall: bool = False,
    ) -> dict:
        """Dispatch an authorized tool request."""

        name = tool_call.name
        arguments = tool_call.arguments

        # Read-only memory access.
        if name == "recall_memories":
            if not (
                allow_memory_recall
                or is_explicit_memory_recall(user_message)
            ):
                return {
                    "success": False,
                    "error": "Memory inspection not authorized.",
                }

            return execute_memory_tool(name, arguments)

        # Standard memory writes are proposals, never direct executions.
        if name in {"remember_fact", "forget_fact"}:

            if name == "remember_fact":
                required = {"category", "key", "value"}
            else:
                required = {"key"}

            if set(arguments) != required:
                return {
                    "success": False,
                    "error": "Invalid memory tool arguments.",
                }

            if name == "forget_fact":
                record = get_fact_record(arguments["key"])

                if record is None:
                    return {
                        "success": False,
                        "error": "Memory not found.",
                    }

            result = execute_memory_tool(name, arguments)

            if result.get("requires_confirmation"):
                return {
                    "success": True,
                    "status": "proposed",
                    "action": name,
                    "arguments": arguments,
                }

            return result

        # Collection writes must also pass through confirmation.
        if name in {"add_collection_item", "remove_collection_item"}:

            if not isinstance(arguments, dict):
                return {
                    "success": False,
                    "error": "Invalid collection tool arguments.",
                }

            if set(arguments) != {"key", "item"}:
                return {
                    "success": False,
                    "error": "Invalid collection tool arguments.",
                }

            key = arguments["key"]
            item = arguments["item"]

            if not isinstance(key, str) or not key.strip():
                return {
                    "success": False,
                    "error": "Invalid collection key.",
                }

            if not isinstance(item, str) or not item.strip():
                return {
                    "success": False,
                    "error": "Invalid collection item.",
                }

            record = get_fact_record(key)

            if record is None:
                return {
                    "success": False,
                    "error": "Collection not found.",
                }

            # Restricted memories must not enter the cloud
            # collection modification workflow.
            if record["privacy"] not in {"general", "personal"}:
                return {
                    "success": False,
                    "error": "Collection modification not authorized.",
                }

            # Return a proposal only. Do not change SQLite.
            return {
                "success": True,
                "status": "proposed",
                "action": name,
                "arguments": {
                    "key": key,
                    "item": item,
                },
                "requires_confirmation": True,
            }

        return {
            "success": False,
            "error": f"Tool not authorized: {name}",
        }
