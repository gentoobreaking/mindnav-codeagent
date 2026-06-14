import pytest
from engine.core.supervisor import Supervisor


@pytest.mark.asyncio
async def test_supervisor_routing():
    supervisor = Supervisor()

    # 測試從 Doc 發起，唯一路徑應直接返回 PM
    state_from_doc = {"messages": [], "sender": "Doc"}
    decision = await supervisor.route(state_from_doc)
    print(f"From Doc: {decision.next_node} - Reason: {decision.reason}")
    assert decision.next_node == "PM"

    # 測試從 DevOps 發起，唯一路徑應直接返回 PM
    state_from_devops = {"messages": [], "sender": "DevOps"}
    decision = await supervisor.route(state_from_devops)
    print(f"From DevOps: {decision.next_node} - Reason: {decision.reason}")
    assert decision.next_node == "PM"

    print("Supervisor routing test passed.")

if __name__ == "__main__":
    asyncio.run(test_supervisor_routing())
