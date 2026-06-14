from typing import Dict, Any, Optional
from langchain_core.tools import tool
from engine.child_session import ChildSessionManager


@tool
def spawn_subagent(agent_name: str, objective: str, input_data: Optional[Dict[str, Any]] = None) -> str:
    """在獨立子 session 中 spawn 一個 subagent 執行特定任務。
    agent_name: 要呼叫的 subagent 名稱（如 security, qa, researcher）
    objective: 任務目標說明
    input_data: 可選的輸入資料
    """
    mgr = ChildSessionManager()
    session_id = mgr.create(parent_id=None, agent_name=agent_name)
    if not session_id:
        return f"錯誤: 無法建立 {agent_name} 的子 session（可能超過巢狀深度限制）"

    mgr.update_status(session_id, "running")
    mgr._sessions[session_id].state_snapshot = {
        "objective": objective,
        "input_data": input_data or {},
    }
    return (
        f"已 spawn {agent_name} 子 session: {session_id}\n"
        f"目標: {objective}\n"
        f"子 session 將在獨立上下文中執行，完成後結果會合併回主 session。"
    )


@tool
def list_child_sessions(parent_session_id: Optional[str] = None) -> str:
    """列出當前主 session 的所有子 session 狀態。"""
    mgr = ChildSessionManager()
    all_sessions = mgr._sessions.values()
    if not all_sessions:
        return "目前沒有子 session。"

    lines = ["## 子 session 狀態"]
    for s in all_sessions:
        lines.append(f"- {s.id}: {s.agent_name} [{s.status}] (depth={s.depth})")
    return "\n".join(lines)
