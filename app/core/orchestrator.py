import json

from app.core.context import build_context
from app.core.intent import classify_intent
from app.core.schemas import ToolCall
from app.core.tool_dispatcher import ToolDispatcher
from app.memory.authorization import (
    is_explicit_memory_command,
    is_memory_question,
    is_explicit_memory_recall
)
from app.memory.clarification import create_clarification, clear_clarification, get_clarification
from app.memory.collections import add_to_collection, remove_from_collection
from app.memory.executor import commit_memory_action
from app.memory.facts import get_fact_record, get_cloud_facts
from app.memory.matching import match_existing_memory
from app.memory.pending import (
    get_pending_action,
    clear_pending_action,
    create_pending_action
)
from app.memory.relevance import filter_relevant_memories
from app.memory.semantic import retrieve_semantic_memories
from app.memory.session import (get_session_messages, add_session_message,)
from app.memory.tools import MEMORY_TOOLS, COLLECTION_TOOLS
from app.models.base import BaseLLM

class ChuckOrchestrator:
    """Coordinates CHUCK's conversations and LLM."""

    def __init__(self, llm: BaseLLM):
        self.llm = llm
        self.dispatcher = ToolDispatcher()


    def handle_confirmation(
        self,
        conversation_id: str,
        message: str,
    ) -> dict | None:
        """Process a pending memory confirmation."""

        pending = get_pending_action(conversation_id)

        if pending is None:
            return None

        answer = message.lower().strip(" .!?")

        approved = {
            "yes", "y", "confirm", "sure",
            "go ahead", "do it",
        }

        rejected = {
            "no", "n", "cancel", "never mind", "nope",
        }

        if answer in approved:
            # Consume the pending action before executing.
            # A confirmation cannot be reused.
            clear_pending_action(conversation_id)

            action = pending["action"]
            arguments = pending["arguments"]

            if action in {
                "add_collection_item",
                "remove_collection_item",
            }:
                try:
                    # Validate the pending payload again.
                    if (
                        not isinstance(arguments, dict)
                        or set(arguments) != {"key", "item"}
                        or not all(
                            isinstance(arguments[k], str)
                            and arguments[k].strip()
                            for k in ("key", "item")
                        )
                    ):
                        raise ValueError(
                            "Invalid collection operation."
                        )

                    key = arguments["key"]
                    item = arguments["item"]

                    if action == "add_collection_item":
                        updated = add_to_collection(key, item)
                        reply = (
                            f"Done. Added {item} to {key}. "
                            f"The collection now has {len(updated)} items."
                        )
                    else:
                        updated = remove_from_collection(key, item)
                        reply = (
                            f"Done. Removed {item} from {key}. "
                            f"The collection now has {len(updated)} items."
                        )

                except (
                    KeyError,
                    ValueError,
                    TypeError,
                    PermissionError,
                ) as exc:
                    reply = (
                        "I couldn't complete that collection change: "
                        f"{exc}"
                    )

            elif action in {"remember_fact", "forget_fact"}:
                result = commit_memory_action(
                    action,
                    arguments,
                )

                if result["success"]:
                    reply = (
                        f"Done. Memory {result['action']}: "
                        f"{result['key']}."
                    )
                else:
                    reply = result.get(
                        "message",
                        "I couldn't complete that memory operation.",
                    )

            else:
                reply = (
                    "That pending memory action is not authorized."
                )

        elif answer in rejected:
            clear_pending_action(conversation_id)
            reply = "Understood. No memory changes made."

        else:
            # Keep the pending operation until a clear decision.
            return {
                "conversation_id": conversation_id,
                "response": (
                    "I still have a memory change awaiting confirmation. "
                    "Please reply yes to approve it, no to reject it, "
                    "or cancel to discard it."
                ),
            }

        add_session_message(conversation_id, "user", message)
        add_session_message(conversation_id, "assistant", reply)

        return {
            "conversation_id": conversation_id,
            "response": reply,
        }


    def handle_clarification(
        self,
        conversation_id: str,
        message: str,
    ) -> str | None:
        """Resolve an ambiguous memory update."""

        pending = get_clarification(conversation_id)

        if pending is None:
            return None

        # Allow cancellation without calling the LLM.
        if message.strip().lower() in {
            "cancel", "nevermind", "never mind"
        }:
            clear_clarification(conversation_id)
            return "Cancelled. No memory changes made."

        candidate_keys = pending["candidate_keys"]

        # Ask the LLM to interpret the user's clarification.
        result = self.llm.request(
            messages=[
                {
                    "role": "user",
                    "content": json.dumps({
                        "reply": message,
                        "candidate_keys": candidate_keys,
                    }),
                }
            ],
            instructions="""
            You resolve clarification replies for memory updates.

            Select the existing memory key the user means.

            Rules:
            - Interpret natural language.
            - Select only from the supplied candidate keys.
            - If the reply is ambiguous, return null.
            - Never invent a key.
            - Never execute an operation.
            - Return valid JSON only.

            Format:
            {"key": "selected_key"}
            Or:
            {"key": null}
            """,
            tools=None,
        )

        try:
            selected_key = json.loads(result.text).get("key")
        except (ValueError, TypeError, AttributeError):
            selected_key = None

        # Validate the selection against the original candidates.
        if selected_key not in candidate_keys:
            return (
                "I'm still not sure which memory you mean. "
                "Could you be more specific, or say cancel?"
            )

        # Recheck the database and privacy classification.
        existing = get_fact_record(selected_key)

        if existing is None:
            clear_clarification(conversation_id)
            return "That memory no longer exists."

        if existing["privacy"] not in {"general", "personal"}:
            clear_clarification(conversation_id)
            return "That memory is restricted and cannot be updated here."

        if pending["action"] != "remember_fact":
            clear_clarification(conversation_id)
            return "Unsupported clarification operation."

        arguments = {
            **pending["arguments"],
            "key": selected_key,
            "category": existing["category"],
        }

        # Validate the prepared change through our dispatcher.
        tool_call = ToolCall(
            id="clarified_update",
            name="remember_fact",
            arguments=arguments,
        )

        outcome = self.dispatcher.execute(
            tool_call=tool_call,
            user_message=message,
        )

        if outcome.get("status") != "proposed":
            clear_clarification(conversation_id)
            return outcome.get(
                "error",
                "I couldn't prepare that change.",
            )

        # Never commit immediately after clarification.
        # Require a separate confirmation.
        create_pending_action(
            conversation_id,
            "remember_fact",
            arguments,
        )

        clear_clarification(conversation_id)

        return (
            f"Change {selected_key.replace('_', ' ')} "
            f"from '{existing['value']}' "
            f"to '{arguments['value']}'? "
            "Reply yes or no."
        )

    def chat(self, conversation_id: str, message: str) -> dict:
        """Handle a complete CHUCK conversation turn."""

        message = message.strip()

        if not message:
            return {
                "conversation_id": conversation_id,
                "response": "You've said precisely nothing. Impressive.",
            }

        # STEP 1: Handle pending memory confirmations.
        confirmation = self.handle_confirmation(
            conversation_id,
            message,
        )

        if confirmation is not None:
            return confirmation

        # STEP 2: Handle replies to clarification questions.
        clarification_reply = self.handle_clarification(
            conversation_id,
            message,
        )

        if clarification_reply is not None:
            add_session_message(conversation_id, "user", message)
            add_session_message(
                conversation_id,
                "assistant",
                clarification_reply,
            )

            return {
                "conversation_id": conversation_id,
                "response": clarification_reply,
            }

        # STEP 3: Generate a response using the new tool system.
        reply = self.run_tool_cycle(
            conversation_id=conversation_id,
            message=message,
        )

        # STEP 4: Store temporary conversation context.
        add_session_message(conversation_id, "user", message)
        add_session_message(conversation_id, "assistant", reply)

        return {
            "conversation_id": conversation_id,
            "response": reply,
        }

    def run_tool_cycle(
        self,
        conversation_id: str,
        message: str,
    ) -> str:
        """Execute one read-only LLM tool cycle."""

        # 1. Build conversation context
        history = get_session_messages(conversation_id)

        messages = history + [
            {"role": "user", "content": message}
        ]

        # Retrieve cloud-permitted memories using semantic similarity.
        candidates = retrieve_semantic_memories(
            query=message,
            limit=5,
        )

        # Remove candidates that don't actually answer the question.
        relevant_facts = filter_relevant_memories(
            llm=self.llm,
            query=message,
            candidates=candidates,
        )

        # Build CHUCK's context using verified relevant memories.
        instructions = build_context(
            messages,
            relevant_facts=relevant_facts,
        )

        # 2. Understand the user's intent.
        intent_result = classify_intent(self.llm, message)
        intent = intent_result["intent"]

        # 3. Determine permitted tools.
        recall_requested = (
            intent == "memory_recall"
            or is_explicit_memory_recall(message)
        )

        
        if recall_requested:
            allowed_names = {"recall_memories"}
        elif is_memory_question(message):
            allowed_names = set()
        elif intent in {"memory_save", "memory_update", "memory_delete"}:
            allowed_names = {
                "add_collection_item",
                "remove_collection_item",
            }

            if intent in {"memory_save", "memory_update"}:
                allowed_names.add("remember_fact")

            if intent == "memory_delete":
                allowed_names.add("forget_fact")
        else:
            allowed_names = set()


        available_tools = [
            tool
            for tool in (MEMORY_TOOLS + COLLECTION_TOOLS)
            if tool["name"] in allowed_names
        ]

        # 4. Ask the LLM
        result = self.llm.request(
            messages=messages,
            instructions=instructions,
            tools=available_tools,
        )


        # 5. Return immediately if no tools requested
        if not result.tool_calls:
            return result.text

        # 6. Execute tool requests through the dispatcher
        tool_results = []

        for call in result.tool_calls:

            # Collection changes require confirmation, just like ordinary memories.
            if call.name in {
                "add_collection_item",
                "remove_collection_item",
            }:
                if call.name not in allowed_names:
                    return "That collection operation isn't authorized."

                return self.handle_tool_proposal(
                    conversation_id=conversation_id,
                    message=message,
                    tool_call=call,
                )
            
            # Memory changes require orchestration and authorization.
            if call.name in {"remember_fact", "forget_fact"}:

                # Updates must target an existing memory.
                if (
                    intent == "memory_update"
                    and call.name == "remember_fact"
                ):
                    # Match the correction against existing cloud-permitted memories.
                    matched_key = match_existing_memory(
                        self.llm,
                        message,
                        conversation_history=history,
                    )

                    if matched_key is None:

                        # Only offer cloud-permitted memories as candidates.
                        candidates = get_cloud_facts()

                        candidate_keys = [
                            fact["key"]
                            for fact in candidates
                        ]

                        if not candidate_keys:
                            return (
                                "I couldn't find an existing memory "
                                "that I can safely update."
                            )

                        # Preserve the unresolved update in temporary RAM.
                        create_clarification(
                            conversation_id=conversation_id,
                            action=call.name,
                            arguments=call.arguments,
                            candidate_keys=candidate_keys,
                        )

                        # Ask the user which memory they intended.
                        options = ", ".join(
                            key.replace("_", " ")
                            for key in candidate_keys
                        )

                        return (
                            "I'm not sure which memory you want to update. "
                            f"Which one did you mean? {options}"
                        )

                    # Independently verify the selected memory.
                    existing = get_fact_record(matched_key)

                    if existing is None:
                        return "That memory no longer exists."

                    if existing["privacy"] in {"local_only", "sensitive"}:
                        return (
                            "That memory is restricted. "
                            "I can't modify it through the cloud model."
                        )

                    # Use the verified existing key, preserving the proposed value.
                    call = ToolCall(
                        id=call.id,
                        name=call.name,
                        arguments={
                            **call.arguments,
                            "key": matched_key,
                            "category": existing["category"],
                        },
                    )

                return self.handle_tool_proposal(
                    conversation_id=conversation_id,
                    message=message,
                    tool_call=call,
                )

            # Read-only tools execute through the dispatcher.
            outcome = self.dispatcher.execute(
                tool_call=call,
                user_message=message,
                allow_memory_recall=recall_requested,
            )

            tool_results.append({
                "call_id": call.id,
                "output": outcome,
            })


        # 7. Return the results to the same LLM
        final_result = self.llm.continue_with_tools(
            messages=messages,
            instructions=instructions,
            continuation=result.continuation,
            tool_results=tool_results,
        )

        # Prevent further tool execution in this prototype
        if final_result.tool_calls:
            return (
                "I couldn't finish that request "
                "within the permitted tool operations."
            )

        return final_result.text


    
    def handle_tool_proposal(
        self,
        conversation_id: str,
        message: str,
        tool_call: ToolCall,
    ) -> str:
        """Authorize, execute, or queue a proposed memory action."""

        action = tool_call.name

        memory_actions = {"remember_fact", "forget_fact"}
        collection_actions = {
            "add_collection_item",
            "remove_collection_item",
        }

        if action not in memory_actions | collection_actions:
            return "Unsupported memory operation."

        # Reject write requests triggered by ordinary questions.
        if is_memory_question(message):
            return "No memory changes made."

        # Validate the proposed operation through the dispatcher.
        result = self.dispatcher.execute(
            tool_call=tool_call,
            user_message=message,
        )

        if result.get("status") != "proposed":
            return result.get(
                "error",
                "I couldn't prepare that memory change.",
            )

        # Use validated arguments, not the original LLM payload.
        arguments = result["arguments"]

        # Preserve existing behavior for ordinary memories.
        if (
            action in memory_actions
            and is_explicit_memory_command(message, action)
        ):
            outcome = commit_memory_action(
                action,
                arguments,
            )

            if outcome["success"]:
                return (
                    f"Done. Memory {outcome['action']}: "
                    f"{outcome['key']}."
                )

            return outcome.get(
                "message",
                "I couldn't complete that memory operation.",
            )

        # Collection changes always require confirmation.
        create_pending_action(
            conversation_id,
            action,
            arguments,
        )

        if action == "add_collection_item":
            return (
                f"Add '{arguments['item']}' to "
                f"'{arguments['key']}'? "
                "Reply yes to confirm or no to cancel."
            )

        if action == "remove_collection_item":
            return (
                f"Remove '{arguments['item']}' from "
                f"'{arguments['key']}'? "
                "Reply yes to confirm or no to cancel."
            )

        label = "save" if action == "remember_fact" else "delete"

        return f"Shall I {label} this memory? {arguments}"