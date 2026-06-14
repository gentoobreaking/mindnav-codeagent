import json
import logging
import os
from typing import Optional

from langchain_core.tools import tool
from engine.db.kanban_db import KanbanDB

logger = logging.getLogger(__name__)

_HERMES_ENV = "HERMES_KANBAN_TASK"
_DISABLED_MSG = json.dumps({"error": "tool not available", "reason": "HERMES_KANBAN_TASK not set"})


def _active_task_id() -> Optional[str]:
    return os.environ.get(_HERMES_ENV) or None


def _check_active() -> Optional[str]:
    tid = _active_task_id()
    if not tid:
        return _DISABLED_MSG
    return None


@tool
def kanban_show(task_id: str = None):
    """讀取當前或指定的 Kanban 任務詳情（含 body, status, priority, assignee 等完整欄位）。
    若不傳 task_id，則從 HERMES_KANBAN_TASK 環境變數讀取當前任務。"""
    tid = task_id or _active_task_id()
    if not tid:
        return _DISABLED_MSG
    ctx = KanbanDB.get_worker_context(tid)
    return json.dumps(ctx, ensure_ascii=False, default=str)


@tool
def kanban_list(assignee: str = None, status: str = None, tenant: str = None, limit: int = 50):
    """列出 Kanban 任務，支援依 assignee / status / tenant 過濾。"""
    tasks, total = KanbanDB.list_tasks(
        status=status,
        assignee=assignee,
        limit=limit,
    )
    if tenant:
        tasks = [t for t in tasks if t.get("tenant") == tenant]
    return json.dumps({"total": total, "tasks": tasks}, ensure_ascii=False, default=str)


@tool
def kanban_create(task_id: str, title: str, body: str = "", assignee: str = "",
                  parents: list = None):
    """建立一筆新的 Kanban 任務。task_id 與 title 必填，可選 body、assignee、parents（父任務 ID 列表）。"""
    task = KanbanDB.create_task(
        id=task_id,
        title=title,
        body=body,
        assignee=assignee,
        status="pending",
    )
    if parents:
        for pid in parents:
            KanbanDB.link_tasks(pid, task_id)
    result = {
        "task_id": task["id"],
        "title": task["title"],
        "status": task["status"],
        "parents": parents or [],
    }
    return json.dumps(result, ensure_ascii=False, default=str)


@tool
def kanban_complete(task_id: str = None, summary: str = "", metadata: dict = None):
    """將任務標記為完成，並附上執行摘要與 metadata。若不傳 task_id 則使用 HERMES_KANBAN_TASK。"""
    tid = task_id or _active_task_id()
    if not tid:
        return _DISABLED_MSG
    KanbanDB.update_task(tid, status="done", result=summary)
    KanbanDB.add_event(tid, "completed", "agent", json.dumps({"summary": summary, "metadata": metadata or {}}))
    return json.dumps({"task_id": tid, "status": "done", "summary": summary}, ensure_ascii=False)


@tool
def kanban_block(task_id: str = None, reason: str = ""):
    """封鎖任務，附上封鎖原因。若不傳 task_id 則使用 HERMES_KANBAN_TASK。"""
    tid = task_id or _active_task_id()
    if not tid:
        return _DISABLED_MSG
    KanbanDB.update_task(tid, status="blocked")
    KanbanDB.add_event(tid, "blocked", "agent", reason)
    return json.dumps({"task_id": tid, "status": "blocked", "reason": reason}, ensure_ascii=False)


@tool
def kanban_heartbeat(task_id: str = None, progress: str = ""):
    """發送進度信號，記錄當前執行進度。若不傳 task_id 則使用 HERMES_KANBAN_TASK。"""
    tid = task_id or _active_task_id()
    if not tid:
        return _DISABLED_MSG
    KanbanDB.add_event(tid, "heartbeat", "agent", progress)
    return json.dumps({"task_id": tid, "progress": progress}, ensure_ascii=False)


@tool
def kanban_comment(task_id: str = None, body: str = ""):
    """在任務上添加評論。若不傳 task_id 則使用 HERMES_KANBAN_TASK。"""
    tid = task_id or _active_task_id()
    if not tid:
        return _DISABLED_MSG
    KanbanDB.add_comment(tid, author="agent", body=body)
    return json.dumps({"task_id": tid, "comment": body}, ensure_ascii=False)


@tool
def kanban_link(parent_id: str, child_id: str):
    """建立任務之間的父子依賴關係（parent_id → child_id 的 DAG 邊）。"""
    KanbanDB.link_tasks(parent_id, child_id)
    return json.dumps({"parent_id": parent_id, "child_id": child_id, "linked": True}, ensure_ascii=False)


@tool
def kanban_unblock(task_id: str = None, reason: str = ""):
    """解除任務封鎖，將狀態設回 pending。若不傳 task_id 則使用 HERMES_KANBAN_TASK。"""
    tid = task_id or _active_task_id()
    if not tid:
        return _DISABLED_MSG
    KanbanDB.update_task(tid, status="pending")
    KanbanDB.add_event(tid, "unblocked", "agent", reason)
    return json.dumps({"task_id": tid, "status": "pending", "reason": reason}, ensure_ascii=False)


KANBAN_TOOLS = [
    kanban_show,
    kanban_list,
    kanban_create,
    kanban_complete,
    kanban_block,
    kanban_heartbeat,
    kanban_comment,
    kanban_link,
    kanban_unblock,
]
