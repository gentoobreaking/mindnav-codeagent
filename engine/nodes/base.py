import json
import logging
from typing import Optional, Callable
from langchain_core.prompts import ChatPromptTemplate
from engine.prompt_assembly import PromptAssembler
from engine.db.task_logger import write as log_write
from engine.core.token_budget import get_token_budget_manager
from engine.helpers import get_message_content
from engine.core.error_handling import ErrorHandler

_chain_cache: dict = {}

logger = logging.getLogger(__name__)


def _apply_token_budget(messages: list, sender: str) -> list:
    budget_mgr = get_token_budget_manager()
    truncate_to = budget_mgr.should_truncate(sender, len(messages))
    if truncate_to > 0:
        logger.info(f"[TokenBudget] {sender} over budget, truncating {len(messages)}→{truncate_to} msgs")
        return messages[-truncate_to:]
    return messages


def _record_token_usage(messages: list, response, sender: str) -> None:
    budget_mgr = get_token_budget_manager()
    input_tokens = budget_mgr.estimate_message_tokens(messages)
    output_content = get_message_content(response)
    output_tokens = max(1, len(output_content) // 4)
    total = input_tokens + output_tokens
    budget_mgr.record_usage(sender, total)


async def agent_node(state, config, llm, sender: str, cross_memory: Optional[object] = None) -> dict:
    error_handler = ErrorHandler()
    
    try:
        # Extract task description from last message if possible
        task_description = ""
        if state.get("messages"):
            task_description = get_message_content(state["messages"][-1])

        # Use PromptAssembler for tiered system prompt assembly
        system_messages = PromptAssembler.assemble(
            role=sender,
            task_description=task_description[:1000],  # Limit length for matching
            state=state,
            config=config,
            cross_memory=cross_memory
        )
        
        # Convert SystemMessage objects to (role, content) tuples for ChatPromptTemplate
        formatted_messages = [(msg.type, msg.content) for msg in system_messages]
        formatted_messages.append(("placeholder", "{messages}"))

        # Apply token budget: truncate history if role is over budget
        budgeted_messages = _apply_token_budget(state.get("messages", []), sender)

        # Cache chain per sender to avoid repeated ChatPromptTemplate construction
        cache_key = sender
        if cache_key not in _chain_cache:
            prompt = ChatPromptTemplate.from_messages(formatted_messages)
            _chain_cache[cache_key] = prompt | llm
        chain = _chain_cache[cache_key]
        response = await chain.ainvoke({"messages": budgeted_messages})

        _record_token_usage(budgeted_messages, response, sender)

        return {
            "messages": [response],
            "sender": sender,
            "iteration_count": state.get("iteration_count", 0) + 1,
            "token_usage": get_token_budget_manager().to_state_dict(),
        }
    except Exception as e:
        logger.error(f"[{sender}] Error: {e}")
        return await error_handler.handle_error(state, e, sender)


def create_simple_node(config: dict, llm, sender: str) -> Callable:
    async def node_func(state):
        return await agent_node(state, config, llm, sender)
    return node_func


def wrap_node_fn(node_func, channel=None) -> Callable:
    if channel is None:
        from engine.channels.worker_output import get_channel
        channel = get_channel()

    async def wrapped(state, task_id=None, node_name=None):
        result = await node_func(state)
        if task_id and node_name:
            output = _extract_output(result)
            channel.publish(task_id, node_name, output)
            log_write(task_id, "INFO", "node_output",
                      f"Node {node_name} produced output",
                      {"node": node_name, "output_preview": output[:200]})
        return result

    return wrapped


def _extract_output(result: dict) -> str:
    if result.get("messages"):
        return get_message_content(result["messages"][-1])
    return json.dumps(result, ensure_ascii=False)
