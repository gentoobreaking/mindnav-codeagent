import os
import json
import datetime
from pathlib import Path

REGISTRY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "projects.json")


def _ensure_registry():
    os.makedirs(os.path.dirname(REGISTRY_PATH), exist_ok=True)
    if not os.path.exists(REGISTRY_PATH):
        with open(REGISTRY_PATH, "w") as f:
            json.dump({"projects": {}}, f)


def _read():
    _ensure_registry()
    with open(REGISTRY_PATH) as f:
        return json.load(f)


def _write(data):
    _ensure_registry()
    with open(REGISTRY_PATH, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def register_project(slug: str, name: str, path: str, tasks_dir: str = "", thread_id: str = ""):
    data = _read()
    now = datetime.datetime.now().isoformat()[:10]
    if slug in data["projects"]:
        data["projects"][slug]["updated"] = now
        data["projects"][slug]["path"] = path
        if name:
            data["projects"][slug]["name"] = name
        if tasks_dir:
            data["projects"][slug]["tasks_dir"] = tasks_dir
        if thread_id and thread_id not in data["projects"][slug].get("thread_ids", []):
            data["projects"][slug].setdefault("thread_ids", []).append(thread_id)
    else:
        data["projects"][slug] = {
            "name": name or slug,
            "path": path,
            "tasks_dir": tasks_dir or os.path.expanduser(f"~/Tasks/{slug}/tasks"),
            "created": now,
            "updated": now,
            "thread_ids": [thread_id] if thread_id else [],
        }
    _write(data)
    return data["projects"][slug]


def list_projects():
    data = _read()
    return data["projects"]


def get_project(slug: str):
    data = _read()
    return data["projects"].get(slug)


def delete_project(slug: str):
    data = _read()
    return data["projects"].pop(slug, None)
