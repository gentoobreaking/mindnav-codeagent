import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from unittest.mock import patch, MagicMock, AsyncMock

from langgraph.graph import END
from engine.nodes.task_models import SubTask, TaskPlan
from engine.graph import ProjectState, build_project_graph, _route_after_planner, _dag_router


class TestHybridRouting(unittest.TestCase):
    def test_route_after_planner_linear(self):
        state = {"route": "linear", "task_plan": None, "messages": []}
        result = _route_after_planner(state)
        self.assertEqual(result, "Supervisor")

    def test_route_after_planner_dynamic(self):
        state = {"route": "dynamic", "task_plan": MagicMock(), "messages": []}
        result = _route_after_planner(state)
        self.assertEqual(result, "execute_dag")

    def test_route_after_planner_no_route(self):
        state = {"messages": []}
        result = _route_after_planner(state)
        self.assertEqual(result, "execute_dag")


class TestDAGRouter(unittest.TestCase):
    def test_dag_router_no_task_plan(self):
        state = {"task_plan": None, "completed_task_ids": [], "task_results": {}}
        result = _dag_router(state)
        self.assertEqual(result, END)

    def test_dag_router_all_completed(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
        ]
        task_plan = TaskPlan(thought_process="test", tasks=tasks)
        state = {"task_plan": task_plan, "completed_task_ids": ["task_01"], "task_results": {}, "pending_dependencies": {}}
        result = _dag_router(state)
        self.assertEqual(result, END)

    def test_dag_router_single_task(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
        ]
        task_plan = TaskPlan(thought_process="test", tasks=tasks)
        state = {"task_plan": task_plan, "completed_task_ids": [], "task_results": {}, "pending_dependencies": {}}
        result = _dag_router(state)
        self.assertEqual(result, "task_executor")

    def test_dag_router_multiple_parallel_tasks(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="researcher", objective="t2", input_data="d2", depends_on=[]),
        ]
        task_plan = TaskPlan(thought_process="test", tasks=tasks)
        state = {"task_plan": task_plan, "completed_task_ids": [], "task_results": {}, "pending_dependencies": {}}
        result = _dag_router(state)
        self.assertIsInstance(result, list)
        self.assertEqual(len(result), 2)

    def test_dag_router_with_dependency(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
        ]
        task_plan = TaskPlan(thought_process="test", tasks=tasks)
        state = {"task_plan": task_plan, "completed_task_ids": [], "task_results": {}, "pending_dependencies": {}}
        result = _dag_router(state)
        self.assertEqual(result, "task_executor")

    def test_dag_router_second_task_after_first_completes(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
        ]
        task_plan = TaskPlan(thought_process="test", tasks=tasks)
        state = {"task_plan": task_plan, "completed_task_ids": ["task_01"], "task_results": {}, "pending_dependencies": {}}
        result = _dag_router(state)
        self.assertEqual(result, "task_executor")

    def test_dag_router_invalid_dag(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=["task_02"]),
            SubTask(task_id="task_02", worker_type="coder", objective="t2", input_data="d2", depends_on=["task_01"]),
        ]
        task_plan = TaskPlan(thought_process="test", tasks=tasks)
        state = {"task_plan": task_plan, "completed_task_ids": [], "task_results": {}, "pending_dependencies": {}}
        result = _dag_router(state)
        self.assertEqual(result, END)


class TestGraphConstruction(unittest.TestCase):
    def test_build_graph_compiles(self):
        try:
            graph = build_project_graph(use_redis=False, use_dynamic_tasks=True)
            self.assertIsNotNone(graph)
        except Exception as e:
            self.fail(f"Graph compilation failed: {e}")

    def test_build_graph_without_dynamic_tasks(self):
        try:
            graph = build_project_graph(use_redis=False, use_dynamic_tasks=False)
            self.assertIsNotNone(graph)
        except Exception as e:
            self.fail(f"Graph compilation failed: {e}")

    def test_build_graph_with_redis(self):
        try:
            graph = build_project_graph(use_redis=True)
            self.assertIsNotNone(graph)
        except Exception as e:
            self.skipTest(f"Redis not available: {e}")


class TestProjectState(unittest.TestCase):
    def test_project_state_has_new_fields(self):
        state = ProjectState(
            messages=[],
            tasks=[],
            current_code="",
            docs="",
            iteration_count=0,
            sender="user",
            thread_id="test",
            skills_used=[],
            _outcome_signal=None,
            task_results={},
            completed_task_ids=[],
            pending_dependencies={},
            route="linear",
            task_plan=None,
        )
        self.assertIn("route", state)
        self.assertIn("task_plan", state)
        self.assertIn("task_results", state)
        self.assertIn("completed_task_ids", state)
        self.assertIn("pending_dependencies", state)


class TestSendFanout(unittest.TestCase):
    def test_send_objects_created_correctly(self):
        tasks = [
            SubTask(task_id="task_01", worker_type="coder", objective="t1", input_data="d1", depends_on=[]),
            SubTask(task_id="task_02", worker_type="researcher", objective="t2", input_data="d2", depends_on=[]),
        ]
        task_plan = TaskPlan(thought_process="test", tasks=tasks)
        state = {"task_plan": task_plan, "completed_task_ids": [], "task_results": {}, "pending_dependencies": {}}
        result = _dag_router(state)

        self.assertIsInstance(result, list)
        for item in result:
            self.assertEqual(item.node, "task_executor")
            self.assertIn("task", item.arg)


def run_tests():
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(TestHybridRouting))
    suite.addTests(loader.loadTestsFromTestCase(TestDAGRouter))
    suite.addTests(loader.loadTestsFromTestCase(TestGraphConstruction))
    suite.addTests(loader.loadTestsFromTestCase(TestProjectState))
    suite.addTests(loader.loadTestsFromTestCase(TestSendFanout))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print("\n" + "=" * 60)
    if result.wasSuccessful():
        print("✅ T066C Graph Integration 所有測試通過")
    else:
        print(f"❌ {len(result.failures)} 失敗, {len(result.errors)} 錯誤")
    print("=" * 60)

    return result.wasSuccessful()


if __name__ == "__main__":
    import sys
    success = run_tests()
    sys.exit(0 if success else 1)