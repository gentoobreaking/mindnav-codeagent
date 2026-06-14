import os
import re
import json
import logging
import datetime
import hashlib
import secrets
import glob
from pathlib import Path

from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv(os.path.expanduser("~/.env"))
load_dotenv()

PASSWORD = os.getenv("FRONTEND_PASSWORD", "admin")
TOKEN_STORE: set = set()
TOKEN_EXPIRY: dict = {}
PROJECTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "projects.json")
TASKS_ROOT = os.getenv("TASKS_ROOT", "/app/data/tasks")

app = FastAPI(
    title="MindNav API",
    version="1.0.0",
    description="MindNav CodeAgent REST API — 支援舊版（/api/*）與標準化新版（/api/v1/*）",
    docs_url="/docs" if os.getenv("API_DOCS", "true").lower() == "true" else None,
    redoc_url="/redoc" if os.getenv("API_DOCS", "true").lower() == "true" else None,
)
security = HTTPBearer(auto_error=False)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


logging.basicConfig(level=logging.WARNING)


@app.on_event("startup")
async def _init_logging():
    from frontend_api.logging_config import setup_logging
    setup_logging()


@app.middleware("http")
async def add_deprecation_headers(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/v1/"):
        response.headers["X-Deprecated"] = "true"
        response.headers["X-Migration"] = "/api/v1/ (see X-Deprecated header)"
    return response


# ─── Token helpers ────────────────────────────────────────────────────────────

def _generate_token() -> str:
    token = secrets.token_hex(32)
    TOKEN_STORE.add(token)
    TOKEN_EXPIRY[token] = datetime.datetime.now() + datetime.timedelta(hours=8)
    return token


def _prune_expired_tokens():
    now = datetime.datetime.now()
    for t in [t for t, exp in list(TOKEN_EXPIRY.items()) if exp < now]:
        TOKEN_STORE.discard(t)
        del TOKEN_EXPIRY[t]


def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    _prune_expired_tokens()
    if not credentials or credentials.credentials not in TOKEN_STORE:
        raise HTTPException(status_code=401, detail="未授權")
    return credentials.credentials


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _read_registry() -> dict:
    try:
        with open(PROJECTS_FILE) as f:
            data = json.load(f)
            return data.get("projects", {})
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _parse_frontmatter(content: str) -> dict:
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    if not m:
        return {}
    result = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if ":" in line:
            key, _, val = line.partition(":")
            result[key.strip()] = val.strip()
    return result


def _to_date(raw):
    if isinstance(raw, datetime.date):
        return raw.isoformat()
    if raw and isinstance(raw, str):
        raw = raw.strip()
        if raw:
            return raw
    return ""


def _parse_status(raw):
    if not raw or not isinstance(raw, str):
        return "pending"
    raw = raw.strip().split()[0]
    if raw in ("done", "in-progress", "in_progress", "pending", "skip"):
        return raw
    if raw in ("done",):
        return "done"
    if raw in ("in-progress", "in_progress", "in"):
        return "in-progress"
    return "pending"


def _read_tasks(tasks_dir: str):
    tasks = []
    expanded = os.path.expanduser(tasks_dir)
    if not os.path.isdir(expanded):
        return {"tasks": [], "summary": {"total": 0, "done": 0, "in_progress": 0, "pending": 0, "skipped": 0}}
    for fp in sorted(glob.glob(os.path.join(expanded, "T*.md"))):
        with open(fp) as f:
            raw = f.read()
        fm = _parse_frontmatter(raw)
        title = fm.get("title", Path(fp).stem)
        status_val = _parse_status(fm.get("status", ""))
        priority = fm.get("priority", "medium")
        assignee = fm.get("assignee", "")
        created = _to_date(fm.get("created"))
        updated = _to_date(fm.get("updated"))
        ac_items = re.findall(r"- \[([ x])\] (.+)", raw)
        ac_done = sum(1 for c, _ in ac_items if c == "x")
        ac_total = len(ac_items)
        rel = os.path.relpath(os.path.abspath(fp), TASKS_ROOT)
        tasks.append({
            "id": Path(fp).stem.split("-")[0] if Path(fp).stem.startswith("T") else Path(fp).stem,
            "title": title,
            "status": status_val,
            "priority": priority,
            "assignee": assignee,
            "created": created,
            "updated": updated,
            "ac_done": ac_done,
            "ac_total": ac_total,
            "file_path": rel,
        })
    total = len(tasks)
    done = sum(1 for t in tasks if t["status"] == "done")
    in_progress = sum(1 for t in tasks if t["status"] in ("in-progress", "in_progress"))
    pending = sum(1 for t in tasks if t["status"] in ("pending", ""))
    skipped = sum(1 for t in tasks if t["status"] == "skip")
    return {
        "tasks": tasks,
        "summary": {"total": total, "done": done, "in_progress": in_progress, "pending": pending, "skipped": skipped},
    }


def _scan_tasks_root() -> list:
    projects = []
    registry = _read_registry()
    if not os.path.isdir(TASKS_ROOT):
        return projects
    for entry in sorted(os.listdir(TASKS_ROOT)):
        if entry.startswith("."):
            continue
        tasks_dir = os.path.join(TASKS_ROOT, entry, "tasks")
        if not os.path.isdir(tasks_dir):
            continue
        task_data = _read_tasks(tasks_dir)
        if task_data["summary"]["total"] == 0:
            continue
        reg_info = registry.get(entry, {})
        projects.append({
            "slug": entry,
            "name": reg_info.get("name", entry),
            "path": reg_info.get("path", os.path.join(TASKS_ROOT, entry)),
            "created": reg_info.get("created", ""),
            "updated": reg_info.get("updated", ""),
            "thread_ids": reg_info.get("thread_ids", []),
            "task_summary": task_data["summary"],
        })
    return projects


# ─── Request/Response models ──────────────────────────────────────────────────

class LoginRequest(BaseModel):
    password: str


# ─── Legacy Routes (/api/*) — 向後相容 ───────────────────────────────────────

@app.post("/api/login", tags=["Legacy"])
def login(req: LoginRequest):
    """Legacy: 驗證密碼並回傳訪問令牌（舊格式）。建議遷移到 /api/v1/login"""
    hashed = hashlib.sha256(req.password.encode()).hexdigest()
    expected = hashlib.sha256(PASSWORD.encode()).hexdigest()
    if not secrets.compare_digest(hashed, expected):
        raise HTTPException(status_code=403, detail="密碼錯誤")
    return {"token": _generate_token()}


@app.get("/api/tasks/pending", tags=["Legacy"])
def pending_tasks(_=Depends(verify_token)):
    """Legacy: 列出所有未完成任務（舊格式）。建議遷移到 /api/v1/tasks/pending"""
    rows = []
    for entry in sorted(os.listdir(TASKS_ROOT)):
        if entry.startswith("."):
            continue
        tasks_dir = os.path.join(TASKS_ROOT, entry, "tasks")
        if not os.path.isdir(tasks_dir):
            continue
        task_data = _read_tasks(tasks_dir)
        for t in task_data["tasks"]:
            if t["status"] not in ("done", "skip"):
                t["project"] = entry
                rows.append(t)
    return {"tasks": rows, "total": len(rows)}


@app.get("/api/projects", tags=["Legacy"])
def list_projects(_=Depends(verify_token)):
    """Legacy: 列出所有專案（舊格式）。建議遷移到 /api/v1/projects"""
    return {"projects": _scan_tasks_root()}


@app.get("/api/projects/{slug}/tasks", tags=["Legacy"])
def project_tasks(slug: str, _=Depends(verify_token)):
    """Legacy: 取得專案任務（舊格式）。建議遷移到 /api/v1/projects/{slug}/tasks"""
    tasks_dir = os.path.join(TASKS_ROOT, slug, "tasks")
    if not os.path.isdir(tasks_dir):
        raise HTTPException(status_code=404, detail="專案不存在或無任務")
    return _read_tasks(tasks_dir)


@app.get("/api/projects/{slug}/burndown", tags=["Legacy"])
def project_burndown(slug: str, _=Depends(verify_token)):
    """Legacy: 取得燃盡圖（舊格式）。建議遷移到 /api/v1/projects/{slug}/burndown"""
    tasks_dir = os.path.join(TASKS_ROOT, slug, "tasks")
    if not os.path.isdir(tasks_dir):
        raise HTTPException(status_code=404, detail="專案不存在或無任務")
    data = _read_tasks(tasks_dir)
    end_date = datetime.date.today()
    start_date = None
    parsed = []
    for t in data["tasks"]:
        try:
            created_date = datetime.date.fromisoformat(t["created"]) if t["created"] else end_date
        except (ValueError, TypeError):
            created_date = end_date
        try:
            updated_date = datetime.date.fromisoformat(t["updated"]) if t["updated"] else end_date
        except (ValueError, TypeError):
            updated_date = end_date
        if start_date is None or created_date < start_date:
            start_date = created_date
        parsed.append({"status": t["status"], "created": created_date, "updated": updated_date})
    if not parsed:
        return {"dates": [], "actual": [], "ideal": []}
    active = [p for p in parsed if p["status"] != "skip"]
    active_total = len(active)
    date_range = (end_date - start_date).days + 1
    dates, actual, ideal = [], [], []
    for i in range(date_range):
        d = start_date + datetime.timedelta(days=i)
        dates.append(d.isoformat())
        completed = sum(1 for p in active if p["status"] == "done" and p["updated"] <= d)
        actual.append(active_total - completed)
        ideal.append(max(0, round(active_total * (1 - i / max(date_range - 1, 1)))))
    return {"dates": dates, "actual": actual, "ideal": ideal}


@app.get("/api/file/{slug:path}", tags=["Legacy"])
def serve_file(slug: str):
    """Legacy: 取得任務檔案（舊格式）。建議遷移到 /api/v1/file/{path}"""
    safe = os.path.normpath(slug).lstrip("/")
    full = os.path.join(TASKS_ROOT, safe)
    if not full.startswith(TASKS_ROOT):
        raise HTTPException(status_code=403, detail="路徑不允許")
    if not os.path.isfile(full):
        raise HTTPException(status_code=404, detail="檔案不存在")
    return FileResponse(full)


# ─── Register v1 router ───────────────────────────────────────────────────────

from frontend_api.router_v1 import router as router_v1, sessions_router, config_router, workers_router, kanban_router, analytics_router
from frontend_api.routers.skills_router import skills_router
from frontend_api.routers.git_router import git_router
from frontend_api.routers.role_files import router as role_files_router
from frontend_api.routers.version_history import router as version_history_router
from frontend_api.routers.semantic_classifier import router as semantic_classifier_router
from frontend_api.routers.config_status import router as config_status_router
app.include_router(router_v1)
app.include_router(sessions_router)
app.include_router(config_router)
app.include_router(workers_router)
app.include_router(kanban_router)
app.include_router(analytics_router)
app.include_router(skills_router)
app.include_router(git_router)
app.include_router(role_files_router)
app.include_router(version_history_router)
app.include_router(semantic_classifier_router)
app.include_router(config_status_router)


# ─── SPA fallback ─────────────────────────────────────────────────────────────

@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404)
    index_path = Path(__file__).parent / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>Not Found</h1>", status_code=404)
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("FRONTEND_PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)