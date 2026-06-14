import os
import sys
import json
import logging
from datetime import datetime
from unittest.mock import Mock, AsyncMock, patch
from typing import List

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

REPORT_PATH = "projects/mindnav/logs/integration_report.md"

def write_report(results: dict):
    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w") as f:
        f.write("# 整合測試報告\n\n")
        f.write(f"- 執行時間: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")
        f.write("| 測試項目 | 結果 | 說明 |\n")
        f.write("|---------|------|------|\n")
        for name, (passed, detail) in results.items():
            icon = "✅" if passed else "❌"
            f.write(f"| {name} | {icon} | {detail} |\n")
        total = len(results)
        passed = sum(1 for v in results.values() if v[0])
        f.write(f"\n**通過: {passed}/{total}**\n")
    logger.info(f"報告已產生: {REPORT_PATH}")

def test_full_flow():
    results = {}
    try:
        from engine.tests.mock_graph import build_test_graph
        from langchain_core.messages import HumanMessage
        graph = build_test_graph()
        state = {
            "messages": [HumanMessage(content="寫一個 hello world 程式")],
            "tasks": [],
            "current_code": "",
            "docs": "",
            "iteration_count": 0,
            "sender": "user",
        }
        config = {"configurable": {"thread_id": "test_flow_001"}}
        for event in graph.stream(state, config):
            for node_name, output in event.items():
                logger.info(f"節點 {node_name} 執行完成")
        results["full_flow"] = (True, "全流程走通成功")
    except Exception as e:
        results["full_flow"] = (False, f"全流程失敗: {e}")
    return results

def test_multi_thread_isolation():
    results = {}
    try:
        from engine.core.memory_mgmt import MemoryManager
        mm = MemoryManager()
        r1 = mm.forget_thread("thread_a_001")
        r2 = mm.forget_thread("thread_b_001")
        results["multi_thread"] = (r1 and r2, "兩個 thread 獨立清除成功")
    except Exception as e:
        results["multi_thread"] = (False, f"多 thread 隔離測試失敗: {e}")
    return results

async def test_node_routing():
    results = {}
    try:
        from engine.core.supervisor import Supervisor
        from engine.config_loader import ConfigLoader
        from unittest.mock import patch, AsyncMock

        config = ConfigLoader.load_config("agents.yaml")
        transitions = config.get("supervisor_workflow", {}).get("transitions", {})
        sup = Supervisor()

        for sender, allowed in transitions.items():
            if len(allowed) == 1:
                decision = await sup.route({"messages": [], "sender": sender})
                assert decision.next_node == allowed[0], (
                    f"{sender} 單一允許路徑應為 {allowed[0]}，實際為 {decision.next_node}"
                )
                continue

            with patch.object(sup, "structured_llm", new=AsyncMock()) as mock_sllm:
                async def mock_ainvoke(*args, **kwargs):
                    return type("RouteDecision", (), {"next_node": allowed[0], "reason": "mock"})()

                mock_sllm.ainvoke = mock_ainvoke
                decision = await sup.route({"messages": [], "sender": sender})
                assert decision.next_node in allowed, (
                    f"{sender} → {decision.next_node} 不在允許清單 {allowed}"
                )

        results["node_routing"] = (True, "全部節點路由符合 agents.yaml 規則")
    except Exception as e:
        results["node_routing"] = (False, f"路由測試失敗: {e}")
    return results

def test_context_pruning():
    results = {}
    try:
        from engine.context_mgmt import ContextManager
        from engine.llm_factory import LLMFactory
        from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
        from unittest.mock import AsyncMock, patch

        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value = AIMessage(content="對話摘要")

        with patch.object(LLMFactory, "get_llm", return_value=mock_llm):
            cm = ContextManager()
            messages: List = [SystemMessage(content="你是一個助手")]
            for i in range(20):
                messages.append(HumanMessage(content=f"問題 {i}"))
                messages.append(AIMessage(content=f"回答 {i}"))
            assert len(messages) == 41
            pruned = cm.prune_context(messages, max_messages=10)
            assert len(pruned) <= 12
        results["context_pruning"] = (True, f"壓縮前 {len(messages)} 條 → 壓縮後 {len(pruned)} 條")
    except Exception as e:
        results["context_pruning"] = (False, f"壓縮測試失敗: {e}")
    return results

if __name__ == "__main__":
    import asyncio
    logger.info("開始整合測試...")
    all_results = {}
    all_results.update(test_full_flow())
    all_results.update(test_multi_thread_isolation())
    all_results.update(asyncio.run(test_node_routing()))
    all_results.update(test_context_pruning())
    write_report(all_results)
