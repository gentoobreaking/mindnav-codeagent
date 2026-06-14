import logging
from typing import Dict, Any, List, Literal, Optional
from langchain_core.messages import HumanMessage
from engine.nodes.task_models import TaskPlan, SubTask
from engine.llm_factory import LLMFactory
from engine.notification import dispatch as notify
from engine.db.task_logger import write as log_write
from engine.skills.dynamic_parallelism import DynamicParallelism, create_dynamic_parallelism


logger = logging.getLogger(__name__)


def build_pending_dependencies(task_plan: TaskPlan) -> Dict[str, List[str]]:
    pending = {}
    for task in task_plan.tasks:
        pending[task.task_id] = []
        for other in task_plan.tasks:
            if task.task_id in other.depends_on:
                pending[task.task_id].append(other.task_id)
    return pending


def validate_dag(task_plan: TaskPlan) -> tuple[bool, str]:
    task_ids = {t.task_id for t in task_plan.tasks}
    if len(task_ids) != len(task_plan.tasks):
        return False, "Duplicate task_id found"

    for task in task_plan.tasks:
        for dep in task.depends_on:
            if dep not in task_ids:
                return False, f"Task {task.task_id} depends on unknown task {dep}"

    task_map = {t.task_id: t for t in task_plan.tasks}
    visited = set()
    path = []

    def has_cycle(task_id: str) -> bool:
        if task_id in path:
            return True
        if task_id in visited:
            return False

        path.append(task_id)
        t = task_map.get(task_id)
        if t:
            for dep in t.depends_on:
                if has_cycle(dep):
                    return True
        path.pop()
        visited.add(task_id)
        return False

    for task in task_plan.tasks:
        if task.task_id not in visited:
            path.clear()
            if has_cycle(task.task_id):
                return False, f"Circular dependency detected involving {task.task_id}"

    return True, ""


_COMPLEXITY_ORDER = {"low": 0, "medium": 1, "high": 2}
_PRIORITY_ORDER = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}


def _sort_key(task: SubTask) -> tuple:
    complexity = getattr(task, "complexity", "medium")
    priority = getattr(task, "priority", "P2")
    return (
        _COMPLEXITY_ORDER.get(complexity, 1),
        _PRIORITY_ORDER.get(priority, 2),
    )


def get_runnable_tasks(task_plan: TaskPlan, completed_task_ids: List[str]) -> List[SubTask]:
    completed = set(completed_task_ids)

    runnable = []
    for task in task_plan.tasks:
        if task.task_id in completed:
            continue
        if all(dep in completed for dep in task.depends_on):
            runnable.append(task)

    runnable.sort(key=_sort_key)
    return runnable


def should_parallel_execute(
    task_plan: TaskPlan,
    parallelism_config: Optional[Dict] = None
):
    """
    建立並行執行路由器（支援動態並行度）
    
    Args:
        task_plan: 任務計畫
        parallelism_config: 並行度配置
    """
    parallelism_mgr = create_dynamic_parallelism(parallelism_config or {})
    
    def router(state: Dict[str, Any]) -> Literal[str, list]:
        completed = set(state.get("completed_task_ids", []))

        pending = [
            t for t in task_plan.tasks
            if t.task_id not in completed
            and all(dep in completed for dep in t.depends_on)
        ]

        if not pending:
            return "END"

        from langgraph.types import Send
        
        # 使用動態並行度
        plan = parallelism_mgr.get_execution_plan(
            [{"task_id": t.task_id, "objective": t.objective} for t in pending]
        )
        
        parallelism = plan["parallelism"]
        
        if len(pending) > 1 and parallelism > 1:
            # 多任務並行
            batch = pending[:parallelism]
            logger.info(f"[ParallelExecutor] Dispatching {len(batch)} tasks in parallel")
            return [Send("task_executor", {"task": t}) for t in batch]

        return "task_executor"

    return router


async def task_executor_node(state: Dict[str, Any], task: SubTask) -> Dict[str, Any]:
    logger.info(f"[TaskExecutor] Executing task: {task.task_id} (worker: {task.worker_type})")

    from engine.channels.worker_output import get_channel
    channel = get_channel()

    log_write(task.task_id, "INFO", "start", f"Starting task: {task.objective[:300]}",
              {"worker": task.worker_type})
    channel.publish(task.task_id, task.worker_type, f"Starting: {task.objective[:200]}")

    try:
        await notify("task_start", "任務開始",
                     f"任務 {task.task_id} ({task.worker_type}): {task.objective[:200]}",
                     task_id=task.task_id)

        node_fn = _get_worker_node(task.worker_type)
        if not node_fn:
            raise ValueError(f"Unknown worker_type: {task.worker_type}")

        result = await node_fn(task.objective, task.input_data)

        result_summary = str(result)[:500] if result else "no output"
        log_write(task.task_id, "INFO", "node_output", f"Worker {task.worker_type} produced result",
                  {"result_preview": result_summary[:200]})
        log_write(task.task_id, "INFO", "complete", f"Task completed by {task.worker_type}")

        logger.info(f"[TaskExecutor] Task {task.task_id} completed")
        await notify("task_complete", "任務完成",
                     f"任務 {task.task_id} ({task.worker_type}) 成功完成",
                     level="success", task_id=task.task_id)

        channel.publish(task.task_id, task.worker_type, "Task completed")

        return {
            "task_results": {task.task_id: result},
            "completed_task_ids": [task.task_id],
        }

    except Exception as e:
        logger.error(f"[TaskExecutor] Task {task.task_id} failed: {e}")
        log_write(task.task_id, "ERROR", "error", f"Task failed: {e}", {"worker": task.worker_type})
        await notify("task_error", "任務錯誤",
                     f"任務 {task.task_id} ({task.worker_type}) 失敗: {e}",
                     level="error", task_id=task.task_id)
        channel.publish(task.task_id, task.worker_type, f"Error: {e}")
        return {
            "task_results": {task.task_id: {"error": str(e)}},
            "completed_task_ids": [task.task_id],
        }


def _get_worker_node(worker_type: str):
    from engine.nodes import (
        create_coder_node,
        create_researcher_node,
        create_qa_node,
        create_devops_node,
        create_doc_node,
        create_security_node,
    )

    worker_map = {
        "coder": create_coder_node,
        "researcher": create_researcher_node,
        "qa": create_qa_node,
        "devops": create_devops_node,
        "doc": create_doc_node,
        "security": create_security_node,
    }

    factory_fn = worker_map.get(worker_type)
    if not factory_fn:
        return None

    return factory_fn


async def execute_task_simple(worker_type: str, objective: str, input_data: str,
                              task_id: str = None) -> Dict[str, Any]:
    tid = task_id or f"task_{worker_type}"
    node_fn = _get_worker_node(worker_type)
    if not node_fn:
        return {"error": f"Unknown worker_type: {worker_type}"}

    log_write(tid, "INFO", "start", f"Starting simple task: {objective[:300]}",
              {"worker": worker_type})

    try:
        node = node_fn({}, LLMFactory.get_llm(role="coder", temperature=0))

        from engine.channels.worker_output import get_channel
        from engine.nodes.base import wrap_node_fn
        channel = get_channel()
        wrapped = wrap_node_fn(node, channel)

        state = {
            "messages": [HumanMessage(content=f"{objective}\n\n{input_data}")],
            "tasks": [],
            "current_code": "",
            "docs": "",
            "iteration_count": 0,
            "sender": "task_executor",
            "thread_id": "",
            "skills_used": [],
            "task_results": {},
            "completed_task_ids": [],
            "pending_dependencies": {},
        }

        result = await wrapped(state, task_id=worker_type, node_name=worker_type)

        output = result.get("messages", [{}])[-1].content if result.get("messages") else ""
        log_write(tid, "INFO", "node_output", f"Worker {worker_type} produced result",
                  {"result_preview": str(output)[:200]})
        log_write(tid, "INFO", "complete", "Simple task completed")

        return output

    except Exception as e:
        logger.error(f"[execute_task_simple] Error: {e}")
        log_write(tid, "ERROR", "error", f"Simple task failed: {e}", {"worker": worker_type})
        return {"error": str(e)}


def create_task_executor(config: Dict[str, Any] = None):
    """
    建立任務執行器（支援動態並行度配置）
    
    Args:
        config: 配置字典，可包含 max_parallel, min_parallel, load_threshold
    """
    config = config or {}
    parallelism_mgr = create_dynamic_parallelism(config)
    
    async def executor(state: dict):
        task_plan = state.get("task_plan")
        if not task_plan:
            return {"sender": "task_executor", "messages": ["No task plan provided"]}
        
        # 取得可執行任務
        pending = [
            t for t in task_plan.tasks
            if t.task_id not in state.get("completed_task_ids", [])
        ]
        
        # 取得執行計畫
        plan = parallelism_mgr.get_execution_plan(
            [{"task_id": t.task_id, "objective": t.objective} for t in pending]
        )
        
        logger.info(f"[TaskExecutor] Plan: {plan['parallelism']} parallel, "
                   f"{plan['batch_count']} batches, "
                   f"~{plan['estimated_duration']:.1f}s")
        
        # 執行批次
        import asyncio
        results = []
        
        for batch_idx, batch in enumerate(plan["batches"]):
            logger.info(f"[TaskExecutor] Executing batch {batch_idx + 1}/{plan['batch_count']}")
            
            # 檢查是否需要節流
            if parallelism_mgr.should_throttle():
                delay = parallelism_mgr.get_recommended_delay()
                logger.warning(f"[TaskExecutor] Throttling for {delay:.1f}s")
                await asyncio.sleep(delay)
            
            batch_results = await asyncio.gather(*[
                task_executor_node(state, t) for t in batch
            ])
            results.extend(batch_results)
        
        return {
            "sender": "task_executor",
            "task_results": {r.get("task_id", f"task_{i}"): r for i, r in enumerate(results)},
            "completed_task_ids": [r.get("task_id") for r in results if r.get("task_id")],
        }
    
    return executor


def create_task_executor_legacy(config: Dict[str, Any] = None):
    """舊版執行器（向後相容）"""
    return task_executor_node