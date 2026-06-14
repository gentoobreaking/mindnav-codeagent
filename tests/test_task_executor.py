import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from unittest.mock import patch, MagicMock, AsyncMock

from engine.nodes.task_models import SubTask, TaskPlan
from engine.skills.task_executor import (
    validate_dag,
    build_pending_dependencies,
    get_runnable_tasks,
    should_parallel_execute,
    task_executor_node,
    _get_worker_node,
)


class TestValidateDAG(unittest.TestCase):
    def test_valid_linear_dag(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
        ]
        plan = TaskPlan(thought_process="linear", tasks=tasks)
        valid, msg = validate_dag(plan)
        self.assertTrue(valid)
        self.assertEqual(msg, "")

    def test_valid_parallel_dag(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="researcher", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="researcher", objective="t2", input_data="d2", depends_on=[]),
            SubTask(task_id="task_03", worker_type="coder", objective="t3", input_data="d3", depends_on=["task_01", "task_02"]),
        ]
        plan = TaskPlan(thought_process="parallel then combine", tasks=tasks)
        valid, msg = validate_dag(plan)
        self.assertTrue(valid)

    def test_duplicate_task_id(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_01", worker_type="coder", objective="t2", input_data="d2", depends_on=[]),
        ]
        plan = TaskPlan(thought_process="duplicate", tasks=tasks)
        valid, msg = validate_dag(plan)
        self.assertFalse(valid)
        self.assertIn("Duplicate", msg)

    def test_unknown_dependency(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=["task_99"]),
        ]
        plan = TaskPlan(thought_process="unknown dep", tasks=tasks)
        valid, msg = validate_dag(plan)
        self.assertFalse(valid)
        self.assertIn("unknown", msg)

    def test_circular_dependency(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=["task_02"]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
        ]
        plan = TaskPlan(thought_process="circular", tasks=tasks)
        valid, msg = validate_dag(plan)
        self.assertFalse(valid)
        self.assertIn("Circular", msg)

    def test_complex_dag_no_cycle(self):
        tasks = [
            SubTask(task_id="root", worker_type="coder", objective="root", input_data="d", depends_on=[]),
            SubTask(task_id="a", worker_type="coder", objective="a", input_data="d", depends_on=["root"]),
            SubTask(task_id="b", worker_type="coder", objective="b", input_data="d", depends_on=["root"]),
            SubTask(task_id="c", worker_type="coder", objective="c", input_data="d", depends_on=["a", "b"]),
        ]
        plan = TaskPlan(thought_process="complex", tasks=tasks)
        valid, msg = validate_dag(plan)
        self.assertTrue(valid)


class TestBuildPendingDependencies(unittest.TestCase):
    def test_build_pending_map(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
            SubTask(task_id="task_03", worker_type="coder", objective="t3", input_data="d3", depends_on=["task_01", "task_02"]),
        ]
        plan = TaskPlan(thought_process="test", tasks=tasks)
        pending = build_pending_dependencies(plan)

        self.assertEqual(pending["task_01"], ["task_02", "task_03"])
        self.assertEqual(pending["task_02"], ["task_03"])
        self.assertEqual(pending["task_03"], [])


class TestGetRunnableTasks(unittest.TestCase):
    def test_all_completed(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
        ]
        plan = TaskPlan(thought_process="test", tasks=tasks)
        runnable = get_runnable_tasks(plan, ["task_01"])
        self.assertEqual(len(runnable), 0)

    def test_none_completed(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=[]),
        ]
        plan = TaskPlan(thought_process="test", tasks=tasks)
        runnable = get_runnable_tasks(plan, [])
        self.assertEqual(len(runnable), 2)

    def test_partial_completed_with_dependency(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
        ]
        plan = TaskPlan(thought_process="test", tasks=tasks)

        runnable = get_runnable_tasks(plan, [])
        self.assertEqual(len(runnable), 1)
        self.assertEqual(runnable[0].task_id, "task_01")

        runnable = get_runnable_tasks(plan, ["task_01"])
        self.assertEqual(len(runnable), 1)
        self.assertEqual(runnable[0].task_id, "task_02")


class TestShouldParallelExecute(unittest.TestCase):
    def test_single_task_returns_string(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
        ]
        plan = TaskPlan(thought_process="single", tasks=tasks)
        router = should_parallel_execute(plan)
        state = {"completed_task_ids": []}
        result = router(state)
        self.assertEqual(result, "task_executor")

    def test_multiple_tasks_returns_send_list(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="researcher", objective="t2", input_data="d2", depends_on=[]),
        ]
        plan = TaskPlan(thought_process="parallel", tasks=tasks)
        router = should_parallel_execute(plan)
        state = {"completed_task_ids": []}
        result = router(state)
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 2)

    def test_all_completed_returns_end(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
        ]
        plan = TaskPlan(thought_process="done", tasks=tasks)
        router = should_parallel_execute(plan)
        state = {"completed_task_ids": ["task_01"]}
        result = router(state)
        self.assertEqual(result, "END")

    def test_dependency_not_met(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
        ]
        plan = TaskPlan(thought_process="waiting", tasks=tasks)
        router = should_parallel_execute(plan)
        state = {"completed_task_ids": []}
        result = router(state)
        self.assertEqual(result, "task_executor")
        self.assertEqual(result, "task_executor")


class TestGetWorkerNode(unittest.TestCase):
    def test_valid_worker_types(self):
        valid_types = ["coder", "researcher", "qa", "devops", "doc", "security"]
        for wt in valid_types:
            fn = _get_worker_node(wt)
            self.assertIsNotNone(fn, f"Worker type {wt} should be valid")

    def test_invalid_worker_type(self):
        fn = _get_worker_node("unknown_type")
        self.assertIsNone(fn)


class TestTaskExecutorNode(unittest.TestCase):
    def run_sync(self, coro):
        import asyncio
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(coro)
        finally:
            loop.close()

    def test_task_executor_returns_proper_structure(self):
        async def run():
            task = SubTask(
                task_id="test_01",
                worker_type="researcher",
                objective="研究測試",
                input_data="test data",
                depends_on=[]
            )
            state = {}

            mock_node = AsyncMock(return_value={
                "messages": [MagicMock(content="研究結果")]
            })

            with patch("engine.skills.task_executor._get_worker_node", return_value=lambda *args: mock_node):
                result = await task_executor_node(state, task)

            self.assertIn("task_results", result)
            self.assertIn("completed_task_ids", result)
            self.assertEqual(result["completed_task_ids"], ["test_01"])

        self.run_sync(run())

    def test_task_executor_error_handling(self):
        async def run():
            task = SubTask(
                task_id="test_02",
                worker_type="unknown",
                objective="test",
                input_data="data",
                depends_on=[]
            )
            state = {}
            result = await task_executor_node(state, task)
            self.assertIn("task_results", result)
            self.assertIn("test_02", result["task_results"])
            self.assertIn("error", result["task_results"]["test_02"])

        self.run_sync(run())


def run_tests():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()

    suite.addTests(loader.loadTestsFromTestCase(TestValidateDAG))
    suite.addTests(loader.loadTestsFromTestCase(TestBuildPendingDependencies))
    suite.addTests(loader.loadTestsFromTestCase(TestGetRunnableTasks))
    suite.addTests(loader.loadTestsFromTestCase(TestShouldParallelExecute))
    suite.addTests(loader.loadTestsFromTestCase(TestGetWorkerNode))
    suite.addTests(loader.loadTestsFromTestCase(TestTaskExecutorNode))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "=" * 60)
    if result.wasSuccessful():
        print("✅ T066B TaskExecutor 所有測試通過")
    else:
        print(f"❌ {len(result.failures)} 失敗, {len(result.errors)} 錯誤")
    print("=" * 60)

    return result.wasSuccessful()


if __name__ == "__main__":
    import sys
    success = run_tests()
    sys.exit(0 if success else 1)