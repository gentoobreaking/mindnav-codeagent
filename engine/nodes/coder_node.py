import logging
from typing import Optional, Callable
from langchain_core.prompts import ChatPromptTemplate
from engine.nodes.task_models import TechSpec
from engine.core.error_handling import ErrorHandler

logger = logging.getLogger(__name__)

_chain_cache: dict = {}


def _build_techspec_context(state: dict) -> str:
    tech_spec = state.get("tech_spec")
    if not tech_spec:
        return ""
    if isinstance(tech_spec, TechSpec):
        lines = ["## 已決策技術棧（必須遵循）\n"]
        for c in tech_spec.stack:
            lines.append(f"- **{c.domain}**: {c.selected}（理由: {c.reason}）")
        if tech_spec.constraints:
            lines.append("\n### 已知限制")
            for con in tech_spec.constraints:
                lines.append(f"- {con}")
        if tech_spec.summary:
            lines.append(f"\n### 摘要\n{tech_spec.summary}")
        return "\n".join(lines)
    return ""


def create_coder_node(config: dict, llm, tools: Optional[list] = None) -> Callable:
    coder_llm = llm.bind_tools(tools) if tools else llm

    async def coder_node_func(state):
        error_handler = ErrorHandler()
        
        try:
            techspec_context = _build_techspec_context(state)
            base_prompt = config.get("system_prompt", "")
            full_prompt = f"{techspec_context}\n\n{base_prompt}" if techspec_context else base_prompt

            cache_key = f"coder:{hash(full_prompt)}"
            if cache_key not in _chain_cache:
                prompt = ChatPromptTemplate.from_messages([
                    ("system", full_prompt),
                    ("placeholder", "{messages}"),
                ])
                _chain_cache[cache_key] = prompt | coder_llm
            chain = _chain_cache[cache_key]
            response = await chain.ainvoke({"messages": state["messages"]})
            return {
                "messages": [response],
                "sender": "Coder",
                "iteration_count": state.get("iteration_count", 0) + 1,
            }
        except Exception as e:
            logger.error(f"[Coder] Error: {e}")
            return await error_handler.handle_error(state, e, "Coder")
    return coder_node_func
