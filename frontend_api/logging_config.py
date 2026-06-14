import os
import json
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "logs")
LOG_FILE = os.getenv("LOG_FILE", os.path.join(LOG_DIR, "backend.ndjson"))

COMPONENT_MAP: dict[str, str] = {
    "uvicorn": "gateway",
    "uvicorn.access": "gateway",
    "uvicorn.error": "gateway",
    "fastapi": "gateway",
    "router_v1": "gateway",
    "__main__": "gateway",
    "app": "gateway",
    "engine.graph": "agent",
    "engine.llm_factory": "agent",
    "engine.nodes": "agent",
    "engine.skills": "tools",
    "engine.skills.skill_tracker": "tools",
    "engine.skills.task_executor": "tools",
    "engine.skills.manager": "tools",
    "engine.tools": "tools",
    "engine.workers": "cli",
    "engine.workers.coder_worker": "cli",
    "interface": "cli",
    "interface.tg_bot": "cli",
}


def _map_component(logger_name: str) -> str:
    if logger_name in COMPONENT_MAP:
        return COMPONENT_MAP[logger_name]
    for prefix, comp in COMPONENT_MAP.items():
        if logger_name.startswith(prefix):
            return comp
    return "gateway"


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "timestamp": datetime.fromtimestamp(record.created).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z",
            "level": record.levelname,
            "logger": record.name,
            "component": getattr(record, "component", None) or _map_component(record.name),
            "message": record.getMessage(),
        }
        if record.exc_info and record.exc_info[0]:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


from typing import Optional
_handler: Optional[RotatingFileHandler] = None


def setup_logging(level: int = logging.DEBUG) -> str:
    global _handler
    os.makedirs(LOG_DIR, exist_ok=True)
    if _handler:
        return LOG_FILE
    _handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    _handler.setFormatter(JSONFormatter())
    _handler.setLevel(level)
    root = logging.getLogger()
    root.addHandler(_handler)
    root.setLevel(logging.DEBUG)

    for name in ("uvicorn", "uvicorn.access", "uvicorn.error", "fastapi"):
        lg = logging.getLogger(name)
        lg.addHandler(_handler)
        lg.setLevel(logging.DEBUG)
        lg.propagate = False

    return LOG_FILE
