import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from unittest.mock import patch, MagicMock, AsyncMock
from langchain_core.messages import HumanMessage, SystemMessage

from engine.nodes.task_models import SubTask, TaskPlan
from engine.nodes.planner_node import (
    planner_node,
    needs_decomposition,
    create_planner_node,
    PLANNER_SYSTEM_PROMPT,
)


class TestSubTaskModel(unittest.TestCase):
    def test_subtask_defaults(self):
        task = SubTask(
            task_id="task_01",
            worker_type="coder",
            objective="實作登入功能",
            input_data="需要 username, password 欄位"
        )
        self.assertEqual(task.task_id, "task_01")
        self.assertEqual(task.worker_type, "coder")
        self.assertEqual(task.depends_on, [])

    def test_subtask_with_depends(self):
        task = SubTask(
            task_id="task_02",
            worker_type="qa",
            objective="生成測試案例",
            input_data="基於 task_01 的程式碼",
            depends_on=["task_01"]
        )
        self.assertEqual(task.depends_on, ["task_01"])


class TestTaskPlanModel(unittest.TestCase):
    def test_taskplan_structure(self):
        tasks = [
            SubTask(
                task_id="task_01",
                worker_type="researcher",
                objective="研究密碼雜湊標準",
                input_data="2026 密碼安全標準",
                depends_on=[]
            ),
            SubTask(
                task_id="task_02",
                worker_type="coder",
                objective="實作 API",
                input_data="API 規格",
                depends_on=["task_01"]
            )
        ]
        plan = TaskPlan(
            thought_process="先研究再實作",
            tasks=tasks
        )
        self.assertEqual(len(plan.tasks), 2)
        self.assertEqual(plan.tasks[0].task_id, "task_01")
        self.assertEqual(plan.tasks[1].depends_on, ["task_01"])


class TestNeedsDecomposition(unittest.TestCase):
    def test_short_query_is_simple(self):
        self.assertFalse(needs_decomposition("你好"))

    def test_simple_question_is_simple(self):
        self.assertFalse(needs_decomposition("什麼是 Python？"))

    def test_simple_ask_is_simple(self):
        self.assertFalse(needs_decomposition("帮我看看这个代码"))
        self.assertFalse(needs_decomposition("幫我查一下"))
        self.assertFalse(needs_decomposition("what is LangGraph"))

    def test_long_task_needs_decomposition(self):
        text = "請幫我實作一個電商系統，包括用戶註冊、登入、商品管理、訂單系統、庫存管理、支付整合等多個模組，每個模組都需要單獨的單元測試和整合測試"
        self.assertTrue(needs_decomposition(text))

    def test_parallel_keywords_short(self):
        self.assertTrue(needs_decomposition("同時爬取 A、B、C 三個網站的資料"))
        self.assertTrue(needs_decomposition("parallel execution"))

    def test_research_task_short(self):
        self.assertTrue(needs_decomposition("分析比較不同 NoSQL 資料庫的特性"))
        self.assertTrue(needs_decomposition("幫我研究 LangGraph 的架構"))


class TestPlannerNodeOutput(unittest.TestCase):
    def test_simple_task_returns_linear(self):
        async def run():
            state = {"messages": [HumanMessage(content="你好")]}

            class MockLLM:
                pass

            with patch("engine.nodes.planner_node.LLMFactory.get_llm", return_value=MockLLM()):
                result = await planner_node(state)

            self.assertEqual(result["route"], "linear")
            self.assertIsNone(result["task_plan"])

        self.run_sync(run())

    def test_empty_messages_returns_linear(self):
        async def run():
            state = {"messages": []}
            result = await planner_node(state)
            self.assertEqual(result["route"], "linear")

        self.run_sync(run())

    def test_run_sync(self):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete
        finally:
            pass

    def run_sync(self, coro):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(coro)
        finally:
            loop.close()


class TestPlannerNodeWithMockLLM(unittest.TestCase):
    def run_sync(self, coro):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(coro)
        finally:
            loop.close()

    def test_planner_returns_dynamic_on_complex_task(self):
        async def run():
            complex_task = """
            請幫我實作一個部落格系統，包括：
            1. 用戶註冊登入
            2. 文章發布與編輯
            3. 評論功能
            4. 標籤分類
            5. 搜尋功能
            請同時研究最新的 SSR 技術趨勢
            """

            state = {"messages": [HumanMessage(content=complex_task)]}

            mock_plan = TaskPlan(
                thought_process="拆解成多個獨立任務",
                tasks=[
                    SubTask(
                        task_id="task_01",
                        worker_type="researcher",
                        objective="研究 SSR 技術趨勢",
                        input_data="SSR 最新技術",
                        depends_on=[]
                    ),
                    SubTask(
                        task_id="task_02",
                        worker_type="coder",
                        objective="實作用戶系統",
                        input_data="用戶需求規格",
                        depends_on=[]
                    ),
                    SubTask(
                        task_id="task_03",
                        worker_type="coder",
                        objective="實作文章功能",
                        input_data="文章需求規格",
                        depends_on=["task_02"]
                    )
                ]
            )

            mock_llm = MagicMock()
            mock_llm.with_structured_output.return_value.ainvoke = AsyncMock(return_value=mock_plan)

            with patch("engine.nodes.planner_node.LLMFactory.get_llm", return_value=mock_llm):
                result = await planner_node(state)

            self.assertEqual(result["route"], "dynamic")
            self.assertIsNotNone(result["task_plan"])
            self.assertEqual(len(result["task_plan"].tasks), 3)
            self.assertEqual(result["task_plan"].tasks[0].worker_type, "researcher")
            self.assertEqual(result["task_plan"].tasks[2].depends_on, ["task_02"])

        self.run_sync(run())

    def test_llm_failure_falls_back_to_linear(self):
        async def run():
            state = {"messages": [HumanMessage(content="幫我做一個大型系統")]}
            mock_llm = MagicMock()
            mock_llm.with_structured_output.side_effect = Exception("LLM Error")

            with patch("engine.nodes.planner_node.LLMFactory.get_llm", return_value=mock_llm):
                result = await planner_node(state)

            self.assertEqual(result["route"], "linear")
            self.assertIsNone(result["task_plan"])

        self.run_sync(run())


class TestCreatePlannerNode(unittest.TestCase):
    def test_create_planner_node_returns_function(self):
        node = create_planner_node({})
        self.assertTrue(callable(node))


class TestPlannerSystemPrompt(unittest.TestCase):
    def test_prompt_contains_principles(self):
        self.assertIn("最小任務單元", PLANNER_SYSTEM_PROMPT)
        self.assertIn("上下文隔離", PLANNER_SYSTEM_PROMPT)
        self.assertIn("極大化平行度", PLANNER_SYSTEM_PROMPT)
        self.assertIn("死鎖防範", PLANNER_SYSTEM_PROMPT)
        self.assertIn("DAG", PLANNER_SYSTEM_PROMPT)


def run_tests():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(TestSubTaskModel))
    suite.addTests(loader.loadTestsFromTestCase(TestTaskPlanModel))
    suite.addTests(loader.loadTestsFromTestCase(TestNeedsDecomposition))
    suite.addTests(loader.loadTestsFromTestCase(TestPlannerNodeOutput))
    suite.addTests(loader.loadTestsFromTestCase(TestPlannerNodeWithMockLLM))
    suite.addTests(loader.loadTestsFromTestCase(TestCreatePlannerNode))
    suite.addTests(loader.loadTestsFromTestCase(TestPlannerSystemPrompt))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "=" * 60)
    if result.wasSuccessful():
        print("✅ T066A Planner Node 所有測試通過")
    else:
        print(f"❌ {len(result.failures)} 失敗, {len(result.errors)} 錯誤")
    print("=" * 60)

    return result.wasSuccessful()


if __name__ == "__main__":
    import sys
    success = run_tests()
    sys.exit(0 if success else 1)