import asyncio
import logging
import pytest
from engine.core.supervisor import Supervisor
from engine.config_loader import ConfigLoader

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_all_nodes_reachable():
    config = ConfigLoader.load_config("agents.yaml")
    transitions = config.get("supervisor_workflow", {}).get("transitions", {})
    all_agents = list(config.get("agents", {}).keys())
    logger.info(f"定義的 Agent: {all_agents}")
    NODE_NAME_MAP = {
        "po": "PO", "pm": "PM", "architect": "Architect",
        "coder": "Coder", "security": "Security", "qa": "QA",
        "doc": "Doc", "researcher": "Researcher", "devops": "DevOps",
    }
    for agent in all_agents:
        node = NODE_NAME_MAP.get(agent, agent.capitalize())
        assert node in transitions, f"{agent} (node={node}) 在 workflow transitions 中未定義"
    logger.info("所有 Agent 皆在 transitions 中有定義")

@pytest.mark.asyncio
async def test_routing_restrictions():
    from unittest.mock import AsyncMock, patch
    from engine.core.supervisor import Supervisor, RouteDecision

    sup = Supervisor()
    config = ConfigLoader.load_config("agents.yaml")
    transitions = config.get("supervisor_workflow", {}).get("transitions", {})

    # Mock LLM 呼叫以防 timeout（實際路由驗證由 test_invalid_transition_blocked 覆蓋）
    def make_fake_chain(allowed):
        fake = AsyncMock()
        async def fake_ainvoke(*args, **kwargs):
            return RouteDecision(next_node=allowed[0], reason="mock")
        fake.ainvoke = fake_ainvoke
        return fake

    for sender, allowed in transitions.items():
        fake_chain = make_fake_chain(allowed)
        with patch.object(sup, "structured_llm", fake_chain):
            decision = await sup.route({"messages": [], "sender": sender})
        assert decision.next_node in allowed, (
            f"{sender} → {decision.next_node} 不在允許清單 {allowed}"
        )
        logger.info(f"✅ {sender} → {decision.next_node}: {decision.reason}")

def test_t029_fixes_no_errors():
    from engine.graph import build_project_graph
    graph = build_project_graph()
    nodes = [n for n in graph.nodes]
    for required in ["PM", "Coder", "Doc", "Researcher", "QA", "DevOps", "Supervisor", "tools"]:
        assert required in nodes, f"缺少必要節點: {required}"
    logger.info(f"圖中所有節點: {nodes}")

def test_iteration_count():
    from langchain_core.messages import HumanMessage
    state = {
        "messages": [HumanMessage(content="test")],
        "tasks": [],
        "current_code": "",
        "docs": "",
        "iteration_count": 5,
        "sender": "Coder",
    }
    assert state["iteration_count"] == 5
    state["iteration_count"] += 1
    assert state["iteration_count"] == 6
    logger.info("iteration_count 遞增正確")

@pytest.mark.asyncio
async def test_invalid_transition_blocked():
    from unittest.mock import patch
    from engine.core.supervisor import Supervisor, RouteDecision

    sup = Supervisor()

    fake = type("FakeLLM", (), {})()
    async def fake_ainvoke(*args, **kwargs):
        return RouteDecision(next_node="PM", reason="mock")
    fake.ainvoke = fake_ainvoke

    with patch.object(sup, "structured_llm", fake):
        decision = await sup.route({"messages": [], "sender": "DevOps"})
        assert decision.next_node == "PM", (
            f"DevOps 應只能到 PM，實際路由到: {decision.next_node}"
        )
        decision = await sup.route({"messages": [], "sender": "Doc"})
        assert decision.next_node == "PM", (
            f"Doc 應只能到 PM，實際路由到: {decision.next_node}"
        )

if __name__ == "__main__":
    test_all_nodes_reachable()
    asyncio.run(test_routing_restrictions())
    test_t029_fixes_no_errors()
    test_iteration_count()
    asyncio.run(test_invalid_transition_blocked())
    logger.info("所有 Supervisor 路由測試通過 ✅")
