import json
import os
import time
import logging
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Generator

logger = logging.getLogger(__name__)

LOG_DIR = Path(__file__).parent.parent.parent / "data" / "kanban" / "logs"


def _ensure_dir():
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def _path(task_id: str) -> Path:
    return LOG_DIR / f"{task_id}.log"


def write(task_id: str, level: str, type: str, message: str, extra: Optional[dict] = None):
    _ensure_dir()
    entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "level": level,
        "type": type,
        "message": message,
    }
    if extra:
        entry.update(extra)
    try:
        with open(_path(task_id), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:
        logger.warning(f"Failed to write task log for {task_id}: {e}")


def read_tail(task_id: str, tail: int = 50) -> List[dict]:
    path = _path(task_id)
    if not path.exists():
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        tail_lines = lines[-tail:] if tail > 0 else lines
        result = []
        for line in tail_lines:
            line = line.strip()
            if line:
                try:
                    result.append(json.loads(line))
                except json.JSONDecodeError:
                    result.append({"level": "WARN", "type": "raw", "message": line[:500]})
        return result
    except OSError as e:
        logger.warning(f"Failed to read task log for {task_id}: {e}")
        return []


def stream(task_id: str, poll_interval: float = 0.5) -> Generator[str, None, None]:
    path = _path(task_id)
    _ensure_dir()
    if not path.exists():
        path.touch()
    last_size = path.stat().st_size
    yield f"event: connected\ndata: {json.dumps({'status': 'ok', 'task_id': task_id})}\n\n"
    while True:
        try:
            current_size = path.stat().st_size
            if current_size > last_size:
                with open(path, "r", encoding="utf-8") as f:
                    f.seek(last_size)
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        yield f"data: {line}\n\n"
                last_size = current_size
            elif current_size < last_size:
                last_size = 0
        except OSError:
            yield f"event: error\ndata: {json.dumps({'error': 'log file unavailable'})}\n\n"
            break
        time.sleep(poll_interval)
