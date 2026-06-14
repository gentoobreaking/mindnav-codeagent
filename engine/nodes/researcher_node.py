from typing import Callable
from langchain_core.prompts import ChatPromptTemplate

_chain_cache: dict = {}


def create_researcher_node(config: dict, llm) -> Callable:
    async def researcher_node_func(state):
        params = config.get("research_params", {})
        min_limit = params.get("search_min", 1)
        max_limit = params.get("search_limit", 3)
        system_prompt = config.get("system_prompt") + (
            f"\n調研限制: 請蒐集 {min_limit} 到 {max_limit} 個核心資訊源。"
        )

        cache_key = f"researcher:{hash(system_prompt)}"
        if cache_key not in _chain_cache:
            prompt = ChatPromptTemplate.from_messages([
                ("system", system_prompt),
                ("placeholder", "{messages}"),
            ])
            _chain_cache[cache_key] = prompt | llm
        chain = _chain_cache[cache_key]
        response = await chain.ainvoke({"messages": state["messages"]})
        return {
            "messages": [response],
            "sender": "Researcher",
            "iteration_count": state.get("iteration_count", 0) + 1,
        }
    return researcher_node_func
