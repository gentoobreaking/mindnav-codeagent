import logging
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime
from engine.agent_registry import AgentRegistry

logger = logging.getLogger(__name__)

MAX_CHILD_DEPTH = 3


@dataclass
class ChildSession:
    id: str
    parent_id: Optional[str]
    depth: int
    agent_name: str
    status: str  # pending, running, completed, failed
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    completed_at: Optional[str] = None
    messages: List[Any] = field(default_factory=list)
    result: Optional[Dict[str, Any]] = None
    state_snapshot: Optional[Dict[str, Any]] = None


class ChildSessionManager:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self._sessions: Dict[str, ChildSession] = {}
        self._registry = AgentRegistry()

    def create(self, parent_id: Optional[str], agent_name: str) -> Optional[str]:
        parent_depth = 0
        if parent_id and parent_id in self._sessions:
            parent_depth = self._sessions[parent_id].depth

        if parent_depth + 1 > MAX_CHILD_DEPTH:
            logger.warning(f"Child depth would exceed {MAX_CHILD_DEPTH}: parent={parent_id}")
            return None

        agent = self._registry.get(agent_name)
        if not agent:
            logger.warning(f"Unknown agent: {agent_name}")
            return None

        session_id = f"child_{agent_name}_{int(datetime.now().timestamp())}_{len(self._sessions)}"
        session = ChildSession(
            id=session_id,
            parent_id=parent_id,
            depth=parent_depth + 1,
            agent_name=agent_name,
            status="pending",
        )
        self._sessions[session_id] = session
        logger.info(f"Child session created: {session_id} (depth={session.depth}, agent={agent_name})")
        return session_id

    def get(self, session_id: str) -> Optional[ChildSession]:
        return self._sessions.get(session_id)

    def update_status(self, session_id: str, status: str, result: Optional[Dict[str, Any]] = None):
        session = self._sessions.get(session_id)
        if not session:
            return
        session.status = status
        if status in ("completed", "failed"):
            session.completed_at = datetime.now().isoformat()
        if result is not None:
            session.result = result
        logger.info(f"Child session {session_id}: {session.status}")

    def list_children(self, parent_id: str) -> List[ChildSession]:
        return [s for s in self._sessions.values() if s.parent_id == parent_id]

    def get_active_children(self, parent_id: str) -> List[ChildSession]:
        return [s for s in self.list_children(parent_id) if s.status in ("pending", "running")]

    def all_completed(self, parent_id: str) -> bool:
        children = self.list_children(parent_id)
        if not children:
            return True
        return all(s.status in ("completed", "failed") for s in children)

    def merge_result(self, session_id: str, parent_state: Dict[str, Any]) -> Dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session or not session.result:
            return parent_state

        merged = dict(parent_state)
        child_result = session.result

        child_msgs = child_result.get("messages", [])
        if child_msgs:
            merged.setdefault("messages", [])
            merged["messages"] = list(merged["messages"]) + list(child_msgs)

        child_results = child_result.get("task_results", {})
        if child_results:
            merged.setdefault("task_results", {})
            merged["task_results"].update(child_results)

        child_completed = child_result.get("completed_task_ids", [])
        if child_completed:
            merged.setdefault("completed_task_ids", [])
            existing = set(merged["completed_task_ids"])
            for tid in child_completed:
                if tid not in existing:
                    merged["completed_task_ids"].append(tid)

        logger.info(f"Merged child session {session_id} results into parent")
        return merged

    def reset(self):
        self._sessions.clear()
