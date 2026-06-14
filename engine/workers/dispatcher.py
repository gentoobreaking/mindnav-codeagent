import os
import time
import logging
from engine.db.kanban_db import KanbanDB
from engine.config_loader import ConfigLoader

logger = logging.getLogger("Dispatcher")

_MAX_DECOMPOSE_PER_TICK = 3


class Dispatcher:
    def __init__(self, interval_sec: int = 30):
        self.interval_sec = interval_sec
        self._auto_decompose_enabled = False
        self._default_assignee = ""

    def _load_config(self):
        try:
            cfg = ConfigLoader.load_config("agents.yaml")
            self._auto_decompose_enabled = cfg.get("kanban", {}).get("auto_decompose", False)
            self._default_assignee = cfg.get("kanban", {}).get("default_assignee", "")
        except Exception:
            self._auto_decompose_enabled = os.environ.get("KANBAN_AUTO_DECOMPOSE", "").lower() in ("1", "true")
            self._default_assignee = os.environ.get("KANBAN_DEFAULT_ASSIGNEE", "")

    def _auto_decompose(self) -> int:
        if not self._auto_decompose_enabled:
            return 0
        tasks, _ = KanbanDB.list_tasks(status="triage", limit=_MAX_DECOMPOSE_PER_TICK)
        if not tasks:
            return 0
        from engine.skills.kanban_decomposer import decompose_task
        decomposed = 0
        for task in tasks:
            try:
                result = decompose_task(task["id"])
                if "error" not in result:
                    logger.info(f"Auto-decomposed {task['id']} into {result.get('count', 0)} subtasks")
                    decomposed += 1
                else:
                    logger.warning(f"Auto-decompose failed for {task['id']}: {result['error']}")
            except Exception as e:
                logger.error(f"Auto-decompose error for {task['id']}: {e}")
        return decomposed

    def tick(self):
        promoted = KanbanDB.promote_ready_tasks()
        if promoted:
            logger.info(f"Dispatcher: promoted {promoted} tasks to ready")
        decomposed = self._auto_decompose()
        if decomposed:
            logger.info(f"Dispatcher: auto-decomposed {decomposed} triage tasks")

    def run(self):
        self._load_config()
        logger.info(f"Dispatcher started (interval={self.interval_sec}s, auto_decompose={self._auto_decompose_enabled})")
        while True:
            try:
                self.tick()
            except Exception as e:
                logger.error(f"Dispatcher tick error: {e}")
            time.sleep(self.interval_sec)


if __name__ == "__main__":
    d = Dispatcher()
    d.run()
