from typing import List
from langchain_core.messages import BaseMessage, AIMessage
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langchain_core.prompts import ChatPromptTemplate
from unittest.mock import AsyncMock


class MockLLM:
    def __init__(self, responses=None):
        self.responses = responses or ["mock response"]
        self.call_count = 0

    async def ainvoke(self, input_or_messages):
        if isinstance(input_or_messages, dict):
            prompt = input_or_messages
        else:
            prompt = {"messages": input_or_messages}
        idx = min(self.call_count, len(self.responses) - 1)
        self.call_count += 1
        return AIMessage(content=self.responses[idx])

    def bind_tools(self, tools):
        return self

    def with_structured_output(self, schema):
        return self


class MockSupervisor:
    def __init__(self, route_order=None):
        self.route_order = route_order or ["PM", "Coder", "PM", END, END]
        self.call_count = 0

    async def route(self, state):
        idx = min(self.call_count, len(self.route_order) - 1)
        self.call_count += 1
        next_node = self.route_order[idx]
        return type("RouteDecision", (), {"next_node": next_node, "reason": "mock"})()


def build_test_graph(responses=None, route_order=None):
    from engine.graph import ProjectState

    mock_llm = MockLLM(responses)
    mock_supervisor = MockSupervisor(route_order)

    async def mock_agent_node(state, cfg, sender):
        prompt = ChatPromptTemplate.from_messages([
            ("system", cfg.get("system_prompt", "")),
            ("placeholder", "{messages}"),
        ])
        chain = prompt | mock_llm
        response = await chain.ainvoke({"messages": state["messages"]})
        return {
            "messages": [response],
            "sender": sender,
            "iteration_count": state.get("iteration_count", 0) + 1,
        }

    pm_cfg = {"system_prompt": "你是 PM"}
    coder_cfg = {"system_prompt": "你是 Coder"}

    async def pm_node(state):
        return await mock_agent_node(state, pm_cfg, "PM")

    async def coder_node(state):
        return await mock_agent_node(state, coder_cfg, "Coder")

    async def supervisor_node(state):
        decision = await mock_supervisor.route(state)
        return {"sender": decision.next_node, "messages": []}

    builder = StateGraph(ProjectState)
    builder.add_node("Supervisor", supervisor_node)
    builder.add_node("PM", pm_node)
    builder.add_node("Coder", coder_node)
    builder.add_node("tools", ToolNode([]))

    builder.set_entry_point("Supervisor")

    all_nodes = {"PM", "Coder", END}

    def supervisor_router(state):
        return state.get("sender", "PM")

    builder.add_conditional_edges("Supervisor", supervisor_router, {n: n for n in all_nodes})
    builder.add_edge("PM", "Supervisor")
    builder.add_edge("Coder", "Supervisor")

    return builder.compile(checkpointer=MemorySaver())
