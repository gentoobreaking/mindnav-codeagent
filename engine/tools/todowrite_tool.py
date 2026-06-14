import json
import os
from datetime import datetime
from typing import Optional, List
from langchain_core.tools import tool

_TODO_FILE = os.path.join(os.getcwd(), ".opencode", "todowrite.json")
_SESSION_TODOS: list[dict] = []


def _load_todos():
    global _SESSION_TODOS
    if not _SESSION_TODOS and os.path.exists(_TODO_FILE):
        try:
            with open(_TODO_FILE) as f:
                _SESSION_TODOS = json.load(f)
        except (json.JSONDecodeError, OSError):
            _SESSION_TODOS = []


def _save_todos():
    os.makedirs(os.path.dirname(_TODO_FILE), exist_ok=True)
    with open(_TODO_FILE, "w") as f:
        json.dump(_SESSION_TODOS, f, indent=2, ensure_ascii=False)


@tool
def todo_create(items: List[dict]) -> str:
    """建立新的待辦事項清單。每個 item 格式: {"content": "任務描述", "priority": "high/medium/low"}，status 預設 pending。"""
    _load_todos()
    ids = []
    for item in items:
        tid = f"todo-{int(datetime.now().timestamp())}-{len(_SESSION_TODOS)}"
        entry = {
            "id": tid,
            "content": item.get("content", ""),
            "status": "pending",
            "priority": item.get("priority", "medium"),
            "created": datetime.now().isoformat(),
        }
        _SESSION_TODOS.append(entry)
        ids.append(tid)
    _save_todos()
    return f"已建立 {len(ids)} 個待辦事項: {', '.join(ids)}"


@tool
def todo_update(todo_id: str, status: str, content: Optional[str] = None) -> str:
    """更新待辦事項的狀態和內容。status 可為 pending/in_progress/completed/cancelled。"""
    _load_todos()
    for todo in _SESSION_TODOS:
        if todo["id"] == todo_id:
            todo["status"] = status
            todo["updated"] = datetime.now().isoformat()
            if content:
                todo["content"] = content
            _save_todos()
            return f"已更新 {todo_id}: status={status}"
    return f"找不到待辦事項: {todo_id}"


@tool
def todo_list(status: Optional[str] = None) -> str:
    """列出當前工作階段的待辦事項。可選 status 過濾（pending/in_progress/completed/cancelled）。"""
    _load_todos()
    items = _SESSION_TODOS
    if status:
        items = [t for t in items if t["status"] == status]
    if not items:
        return "目前沒有待辦事項。"
    lines = ["## 待辦事項清單"]
    for t in items:
        lines.append(f"- [{t['status']}] {t['id']} ({t['priority']}) {t['content']}")
    return "\n".join(lines)
