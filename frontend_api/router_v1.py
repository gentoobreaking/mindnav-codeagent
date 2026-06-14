import os
import re
import json
import glob
import datetime
import sqlite3
import logging
from typing import Optional, List
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Body, Depends
from pydantic import BaseModel
from fastapi.responses import FileResponse, StreamingResponse

from frontend_api.api_response import ApiResponse, paginate

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).parent.parent / "data"
OUTCOMES_DIR = DATA_DIR / "outcomes"
SUMMARIES_DIR = DATA_DIR / "session_summaries"
MEMORY_DB = DATA_DIR / "cross_session_memory.db"

# ─── v1 main router ──────────────────────────────────────────────────────────

router = APIRouter(prefix="/api/v1", tags=["v1"])

# ─── Helpers (shared) ────────────────────────────────────────────────────────

from fastapi.security import HTTPBearer
from fastapi.security.http import HTTPAuthorizationCredentials

_security = HTTPBearer(auto_error=False)


def _verify_token(credentials: HTTPAuthorizationCredentials = Depends(_security)):
    from app import TOKEN_STORE, TOKEN_EXPIRY
    if not credentials or credentials.credentials not in TOKEN_STORE:
        raise HTTPException(status_code=401, detail="未授權")
    now = datetime.datetime.now()
    if credentials.credentials in TOKEN_EXPIRY and TOKEN_EXPIRY[credentials.credentials] < now:
        TOKEN_STORE.discard(credentials.credentials)
        del TOKEN_EXPIRY[credentials.credentials]
        raise HTTPException(status_code=401, detail="Token 已過期")
    return credentials.credentials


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


def _parse_status(raw: str) -> str:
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
    TASKS_ROOT = os.getenv("TASKS_ROOT", "/app/data/tasks")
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


# ─── Login ────────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    password: str


@router.post("/login", response_model=ApiResponse)
def login(req: LoginRequest):
    """驗證密碼並回傳訪問令牌。"""
    from app import PASSWORD, TOKEN_STORE, TOKEN_EXPIRY
    import hashlib, secrets as _secrets
    hashed = hashlib.sha256(req.password.encode()).hexdigest()
    expected = hashlib.sha256(PASSWORD.encode()).hexdigest()
    if not _secrets.compare_digest(hashed, expected):
        return ApiResponse.err("密碼錯誤")
    token = _secrets.token_hex(32)
    TOKEN_STORE.add(token)
    TOKEN_EXPIRY[token] = datetime.datetime.now() + datetime.timedelta(hours=8)
    return ApiResponse.ok({"token": token})


# ─── Projects ────────────────────────────────────────────────────────────────

@router.get("/projects", response_model=ApiResponse)
def list_projects(_=Depends(_verify_token)):
    """列出所有專案及其任務摘要。"""
    from app import PROJECTS_FILE, TASKS_ROOT
    projects = []
    try:
        with open(PROJECTS_FILE) as f:
            data = json.load(f)
            registry = data.get("projects", {})
    except (FileNotFoundError, json.JSONDecodeError):
        registry = {}
    if os.path.isdir(TASKS_ROOT):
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
    return ApiResponse.ok(projects)


# ─── Tasks ───────────────────────────────────────────────────────────────────

@router.get("/tasks/pending", response_model=ApiResponse)
def pending_tasks(
    _=Depends(_verify_token),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
):
    """列出所有未完成的任務（跨專案）。"""
    from app import TASKS_ROOT
    rows = []
    if os.path.isdir(TASKS_ROOT):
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
    paged = paginate(rows, page, page_size)
    return ApiResponse.ok(paged["items"], {"total": paged["total"], "page": page, "page_size": page_size, "has_more": paged["has_more"]})


@router.get("/projects/{slug}/tasks", response_model=ApiResponse)
def project_tasks(
    slug: str,
    _=Depends(_verify_token),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=500),
):
    """取得指定專案的所有任務。"""
    from app import TASKS_ROOT
    tasks_dir = os.path.join(TASKS_ROOT, slug, "tasks")
    if not os.path.isdir(tasks_dir):
        return ApiResponse.err("專案不存在或無任務")
    data = _read_tasks(tasks_dir)
    paged = paginate(data["tasks"], page, page_size)
    return ApiResponse.ok(
        {"tasks": paged["items"], "summary": data["summary"]},
        {"total": paged["total"], "page": page, "page_size": page_size, "has_more": paged["has_more"]},
    )


@router.get("/projects/{slug}/burndown", response_model=ApiResponse)
def project_burndown(slug: str, _=Depends(_verify_token)):
    """取得專案的燃盡圖資料。"""
    from app import TASKS_ROOT
    tasks_dir = os.path.join(TASKS_ROOT, slug, "tasks")
    if not os.path.isdir(tasks_dir):
        return ApiResponse.err("專案不存在或無任務")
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
        return ApiResponse.ok({"dates": [], "actual": [], "ideal": []})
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
    return ApiResponse.ok({"dates": dates, "actual": actual, "ideal": ideal})


@router.get("/file/{path:path}")
def serve_file(path: str, _=Depends(_verify_token)):
    """取得任務檔案內容（Markdown）。"""
    from app import TASKS_ROOT
    safe = os.path.normpath(path).lstrip("/")
    full = os.path.join(TASKS_ROOT, safe)
    if not full.startswith(os.path.abspath(TASKS_ROOT)):
        raise HTTPException(status_code=403, detail="路徑不允許")
    if not os.path.isfile(full):
        raise HTTPException(status_code=404, detail="檔案不存在")
    return FileResponse(full)


# ─── Sessions router ───────────────────────────────────────────────────────────

sessions_router = APIRouter(prefix="/api/v1/sessions", tags=["Sessions"])


def _load_jsonl(filepath: Path) -> List[dict]:
    if not filepath.exists():
        return []
    rows = []
    with open(filepath) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return rows


def _scan_sessions() -> List[dict]:
    from typing import Dict
    sessions_map: Dict[str, dict] = {}
    today = datetime.datetime.now()
    cutoff = today - datetime.timedelta(days=90)
    for fp in sorted(OUTCOMES_DIR.glob("*.jsonl"), reverse=True):
        try:
            file_date = datetime.datetime.strptime(fp.stem, "%Y-%m-%d")
            if file_date < cutoff:
                continue
        except ValueError:
            pass
        rows = _load_jsonl(fp)
        for row in rows:
            tid = row.get("thread_id", "")
            if not tid:
                continue
            ts = row.get("timestamp", "")
            try:
                dt = datetime.datetime.fromisoformat(ts)
            except (ValueError, TypeError):
                dt = datetime.datetime.now()
            if tid in sessions_map:
                existing = sessions_map[tid]
                if ts > existing.get("timestamp", ""):
                    existing.update({
                        "timestamp": ts, "date": dt.strftime("%Y-%m-%d"),
                        "status": row.get("status", ""), "skills_used": row.get("skills_used", []),
                        "last_sender": row.get("last_sender", ""), "iteration_count": row.get("iteration_count", 0),
                        "outcome": row.get("outcome", ""),
                    })
                    sm = _get_summary(tid)
                    if sm and sm.get("overview"):
                        existing["summary"] = sm["overview"]
            else:
                sm = _get_summary(tid)
                display_summary = row.get("summary", "")
                if sm and sm.get("overview"):
                    display_summary = sm["overview"]
                sessions_map[tid] = {
                    "thread_id": tid,
                    "timestamp": ts,
                    "date": dt.strftime("%Y-%m-%d"),
                    "status": row.get("status", ""),
                    "summary": display_summary,
                    "skills_used": row.get("skills_used", []),
                    "last_sender": row.get("last_sender", ""),
                    "iteration_count": row.get("iteration_count", 0),
                    "outcome": row.get("outcome", ""),
                }
    sessions = sorted(sessions_map.values(), key=lambda x: x.get("timestamp", ""), reverse=True)
    return sessions


def _get_summary(thread_id: str) -> Optional[dict]:
    for fp in SUMMARIES_DIR.glob("*.jsonl"):
        rows = _load_jsonl(fp)
        for row in rows:
            if row.get("thread_id") == thread_id:
                return row.get("summary")
    return None


def _get_outcome(thread_id: str) -> Optional[dict]:
    for fp in OUTCOMES_DIR.glob("*.jsonl"):
        rows = _load_jsonl(fp)
        for row in rows:
            if row.get("thread_id") == thread_id:
                return row
    return None


def _delete_session_from_outcomes(thread_id: str) -> bool:
    deleted = False
    for fp in OUTCOMES_DIR.glob("*.jsonl"):
        rows = _load_jsonl(fp)
        filtered = [r for r in rows if r.get("thread_id") != thread_id]
        if len(filtered) != len(rows):
            with open(fp, "w") as f:
                for r in filtered:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            deleted = True
    return deleted


def _delete_session_from_summaries(thread_id: str) -> bool:
    deleted = False
    for fp in SUMMARIES_DIR.glob("*.jsonl"):
        rows = _load_jsonl(fp)
        filtered = [r for r in rows if r.get("thread_id") != thread_id]
        if len(filtered) != len(rows):
            with open(fp, "w") as f:
                for r in filtered:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            deleted = True
    return deleted


def _get_messages_from_redis(thread_id: str) -> List[dict]:
    """從 Redis checkpointer 讀取完整 message history。"""
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    try:
        from langgraph.checkpoint.redis import RedisSaver
        saver = RedisSaver.from_url(redis_url)
        saver.setup()
        config = {"configurable": {"thread_id": thread_id}}
        checkpoint = saver.get(config)
        if not checkpoint:
            return []
        messages = checkpoint.get("channel_values", {}).get("messages", [])
        result = []
        for msg in messages:
            result.append({
                "type": msg.__class__.__name__,
                "role": getattr(msg, "type", None) or getattr(msg, "role", None),
                "content": getattr(msg, "content", str(msg)),
                "name": getattr(msg, "name", None),
                "id": getattr(msg, "id", None),
            })
        return result
    except ImportError:
        logger.warning("langgraph checkpoint redis not installed")
        return []
    except Exception as e:
        logger.warning(f"Redis checkpointer read failed for {thread_id}: {e}")
        return []


def _delete_messages_from_redis(thread_id: str) -> bool:
    """從 Redis checkpointer 刪除指定 thread 的 checkpoint。"""
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    try:
        from langgraph.checkpoint.redis import RedisSaver
        saver = RedisSaver.from_url(redis_url)
        saver.delete_thread(thread_id)
        return True
    except Exception as e:
        logger.warning(f"Redis checkpointer delete failed for {thread_id}: {e}")
        return False


@sessions_router.get("/live", response_model=ApiResponse)
def get_live_sessions():
    """取得目前正在跑的 sessions（Redis checkpointer 中有最近 checkpoint 的 thread）。"""
    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    try:
        from langgraph.checkpoint.redis import RedisSaver
        saver = RedisSaver.from_url(redis_url)
        saver.setup()
        config = {"configurable": {}}
        live_threads = []
        now = datetime.datetime.now().timestamp() * 1000
        cutoff = now - 10 * 60 * 1000
        for cp in saver.list(config, limit=200):
            ts = cp.checkpoint.get("ts", "") if cp.checkpoint else ""
            if ts:
                try:
                    from datetime import datetime
                    if isinstance(ts, str):
                        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                        if dt.timestamp() * 1000 >= cutoff:
                            live_threads.append(cp.config["configurable"]["thread_id"])
                except Exception:
                    pass
        return ApiResponse.ok({"live_threads": live_threads, "count": len(live_threads)})
    except ImportError:
        logger.warning("langgraph checkpoint redis not installed")
        return ApiResponse.ok({"live_threads": [], "count": 0})
    except Exception as e:
        logger.warning(f"Live sessions check failed: {e}")
        return ApiResponse.ok({"live_threads": [], "count": 0, "error": str(e)})


@sessions_router.get("", response_model=ApiResponse)
def list_sessions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: Optional[str] = Query(None, description="Full-text search query"),
    date_from: Optional[str] = Query(None),
    date_to: Optional[str] = Query(None),
):
    """列出所有 session（支援分頁和過濾）。"""
    sessions = _scan_sessions()
    if date_from:
        try:
            df = datetime.datetime.strptime(date_from, "%Y-%m-%d")
            sessions = [s for s in sessions if datetime.datetime.fromisoformat(s["timestamp"]) >= df]
        except ValueError:
            pass
    if date_to:
        try:
            dt = datetime.datetime.strptime(date_to, "%Y-%m-%d")
            sessions = [s for s in sessions if datetime.datetime.fromisoformat(s["timestamp"]) <= dt]
        except ValueError:
            pass
    if q and MEMORY_DB.exists():
        try:
            conn = sqlite3.connect(str(MEMORY_DB))
            cursor = conn.execute(
                "SELECT thread_id FROM session_memories_fts WHERE session_memories_fts MATCH ? LIMIT 200",
                (q,),
            )
            matched_ids = {r[0] for r in cursor.fetchall()}
            conn.close()
            sessions = [s for s in sessions if s["thread_id"] in matched_ids] if matched_ids else []
        except Exception as e:
            logger.warning(f"FTS search failed: {e}")
    paged = paginate(sessions, page, page_size)
    return ApiResponse.ok(paged["items"], {"total": paged["total"], "page": page, "page_size": page_size, "has_more": paged["has_more"]})


@sessions_router.get("/search", response_model=ApiResponse)
def search_sessions(
    q: str = Query(..., min_length=1),
    limit: int = Query(20, ge=1, le=100),
):
    """全文搜索 session 內容（FTS5）。"""
    if not MEMORY_DB.exists():
        return ApiResponse.ok([])
    results = []
    try:
        conn = sqlite3.connect(str(MEMORY_DB))
        cursor = conn.execute(
            """
            SELECT sm.thread_id, sm.timestamp, sm.overview, sm.full_text
            FROM session_memories sm
            JOIN session_memories_fts fts ON sm.id = fts.rowid
            WHERE session_memories_fts MATCH ?
            ORDER BY bm25(session_memories_fts) LIMIT ?
            """,
            (q, limit),
        )
        for thread_id, timestamp, overview, full_text in cursor.fetchall():
            results.append({"thread_id": thread_id, "timestamp": timestamp, "overview": overview, "snippet": (full_text or "")[:200]})
        conn.close()
    except Exception as e:
        logger.warning(f"FTS search failed: {e}")
        return ApiResponse.err(f"Search failed: {e}")
    return ApiResponse.ok(results)


@sessions_router.get("/{thread_id}", response_model=ApiResponse)
def get_session(thread_id: str):
    """取得指定 session 的詳細資訊（摘要 + outcomes + cross_memory）。"""
    outcome = _get_outcome(thread_id)
    summary = _get_summary(thread_id)
    if not outcome and not summary:
        return ApiResponse.err("Session 不存在")
    session = {"thread_id": thread_id, "outcome": outcome, "summary": summary}
    messages = _get_messages_from_redis(thread_id)
    if messages:
        session["messages"] = messages
    if MEMORY_DB.exists():
        try:
            conn = sqlite3.connect(str(MEMORY_DB))
            cursor = conn.execute(
                "SELECT thread_id, timestamp, overview, decisions, outcomes, tech_choices, pending, full_text FROM session_memories WHERE thread_id = ?",
                (thread_id,),
            )
            row = cursor.fetchone()
            if row:
                session["cross_memory"] = {"overview": row[2], "decisions": row[3], "outcomes": row[4], "tech_choices": row[5], "pending": row[6], "full_text": row[7]}
            conn.close()
        except Exception as e:
            logger.warning(f"Cross memory lookup failed: {e}")
    return ApiResponse.ok(session)


@sessions_router.delete("/{thread_id}", response_model=ApiResponse)
def delete_session(thread_id: str):
    """刪除指定的 session（從 outcomes、summaries、cross_memory、Redis）。"""
    o_deleted = _delete_session_from_outcomes(thread_id)
    s_deleted = _delete_session_from_summaries(thread_id)
    r_deleted = _delete_messages_from_redis(thread_id)
    if MEMORY_DB.exists():
        try:
            conn = sqlite3.connect(str(MEMORY_DB))
            conn.execute("DELETE FROM session_memories WHERE thread_id = ?", (thread_id,))
            conn.commit()
            conn.close()
        except Exception as e:
            logger.warning(f"Cross memory delete failed: {e}")
    if not o_deleted and not s_deleted and not r_deleted:
        return ApiResponse.err("Session 不存在或已刪除")
    return ApiResponse.ok({"deleted": True, "thread_id": thread_id})


# ─── Logs ──────────────────────────────────────────────────────────────────────

def _parse_ndjson_line(line: str) -> Optional[dict]:
    line = line.strip()
    if not line:
        return None
    try:
        return json.loads(line)
    except json.JSONDecodeError:
        return None


def _read_log_entries(
    log_file: str,
    log_type: str = "gateway",
    level: str = "ALL",
    component: str = "all",
    lines: int = 100,
) -> list[dict]:
    if not os.path.isfile(log_file):
        return []

    from typing import Dict, Set, Optional
    type_filter: Dict[str, Optional[Set[str]]] = {
        "agent": {"agent", "tools"},
        "errors": None,
        "gateway": {"gateway"},
    }
    comp_set = type_filter.get(log_type)
    level_filter: Optional[Set[str]] = None if level == "ALL" else {level}

    entries: list[dict] = []
    with open(log_file, "r", encoding="utf-8") as f:
        for line in f:
            entry = _parse_ndjson_line(line)
            if not entry:
                continue
            comp = entry.get("component", "")
            lvl = entry.get("level", "")
            if comp_set is not None and comp not in comp_set:
                continue
            if log_type == "errors" and lvl != "ERROR":
                continue
            if level_filter is not None and lvl not in level_filter:
                continue
            if component != "all" and comp != component:
                continue
            entries.append(entry)

    entries.reverse()
    return entries[:lines]


def _log_file_stats(log_file: str) -> dict:
    info = {"path": log_file, "exists": os.path.isfile(log_file), "size": 0, "total_lines": 0}
    if info["exists"]:
        info["size"] = os.path.getsize(log_file)
        with open(log_file, "r", encoding="utf-8") as f:
            info["total_lines"] = sum(1 for _ in f)
    return info


@router.get("/logs", response_model=ApiResponse)
def get_logs(
    _=Depends(_verify_token),
    type: str = Query("gateway", description="Log source: agent / errors / gateway"),
    level: str = Query("ALL", description="Filter by level: ALL / DEBUG / INFO / WARNING / ERROR"),
    component: str = Query("all", description="Filter by component: all / gateway / agent / tools / cli / cron"),
    lines: int = Query(100, description="Number of lines to return (max 500)", ge=10, le=500),
):
    from logging_config import LOG_FILE

    entries = _read_log_entries(LOG_FILE, type, level, component, lines)
    stats = _log_file_stats(LOG_FILE)

    return ApiResponse.ok({
        "entries": entries,
        "file_info": stats,
    }, {
        "total": stats["total_lines"],
        "page": 1,
        "page_size": lines,
        "has_more": False,
        "extra": {
            "levels": ["ALL", "DEBUG", "INFO", "WARNING", "ERROR"],
            "components": ["all", "gateway", "agent", "tools", "cli", "cron"],
        },
    })


# ─── API Keys ──────────────────────────────────────────────────────────────────

from fastapi import Request


def _verify_localhost(request: Request):
    host = request.client.host if request.client else ""
    if host not in ("127.0.0.1", "::1", "localhost"):
        import os
        if os.getenv("ALLOW_REMOTE_KEYS", "").lower() not in ("1", "true"):
            raise HTTPException(status_code=403, detail="API Keys 管理僅限 localhost")


@router.get("/keys", response_model=ApiResponse)
def list_keys(_=Depends(_verify_token), __=Depends(_verify_localhost)):
    """列出所有環境變數與 API keys（已遮罩敏感值）。"""
    from keys_manager import get_all_keys, CATEGORIES
    keys = get_all_keys()
    return ApiResponse.ok({
        "keys": keys,
        "categories": CATEGORIES,
    })


class SetKeyRequest(BaseModel):
    name: str
    value: str


@router.post("/keys", response_model=ApiResponse)
def upsert_key(req: SetKeyRequest, _=Depends(_verify_token), __=Depends(_verify_localhost)):
    """設定或更新一個環境變數。"""
    from keys_manager import set_key
    import re
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", req.name):
        return ApiResponse.err(f"無效的變數名稱: {req.name}")
    if not req.value:
        return ApiResponse.err("值不能為空")
    result = set_key(req.name, req.value)
    return ApiResponse.ok(result)


@router.delete("/keys/{name}", response_model=ApiResponse)
def remove_key(name: str, _=Depends(_verify_token), __=Depends(_verify_localhost)):
    """刪除一個環境變數（從 .env 中移除）。"""
    from keys_manager import delete_key
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name):
        return ApiResponse.err(f"無效的變數名稱: {name}")
    deleted = delete_key(name)
    if not deleted:
        return ApiResponse.err(f"變數不存在: {name}")
    return ApiResponse.ok({"name": name, "deleted": True})


# ─── Config router ────────────────────────────────────────────────────────────

from typing import Union

import yaml

config_router = APIRouter(prefix="/api/v1/config", tags=["Config"])

CONFIG_PATH = Path(__file__).parent.parent / "config" / "agents.yaml"

CONFIG_TABS = [
  {"id": "model",     "label": "🤖 Model"},
  {"id": "semantic", "label": "🧠 Semantic"},
  {"id": "agents",  "label": "👥 Agents"},
  {"id": "workflow", "label": "🔀 Workflow"},
  {"id": "rag",    "label": "📚 RAG"},
  {"id": "skills", "label": "🛠  Skills"},
  {"id": "memory", "label": "🧠 Memory"},
  {"id": "system", "label": "⚙️  System"},
]

from typing import Dict
CONFIG_SCHEMA: Dict[str, Dict[str, dict]] = {
  "model": {
    "providers":       {"type": "dict",       "label": "API Providers",         "hint": "nvidia / hf endpoint URLs"},
    "fallback":        {"type": "dict",        "label": "Fallback Models",       "hint": "模型候補清單（key: 層級, value: 模型列表）"},
  },
  "semantic": {
    "semantic_classifier": {"type": "dict", "label": "Semantic Classifier", "hint": "小型模型配置與快取設定"},
  },
  "agents": {
    "agents":          {"type": "agents",      "label": "Agent Definitions",     "hint": "各角色模型與授權技能"},
  },
  "workflow": {
    "supervisor_workflow": {"type": "dict",   "label": "Supervisor Workflow",  "hint": "狀態轉換規則與路由優化"},
    "route_optimization":  {"type": "dict",    "label": "Route Optimization",   "hint": "路由優化"},
    "node_rules":      {"type": "dict",       "label": "Node Rules",            "hint": "各節點委派權限"},
  },
  "rag": {
    "rag_config":      {"type": "dict",       "label": "RAG Config",            "hint": "同步間隔、路徑、忽略規則"},
  },
  "skills": {
    "auto_skill_extraction": {"type": "dict", "label": "Auto Skill Extraction", "hint": "自動技能擷取"},
    "skill_matching":   {"type": "dict",       "label": "Skill Matching",       "hint": "技能匹配"},
    "skills_guard":    {"type": "dict",       "label": "Skills Guard",         "hint": "技能白名單"},
    "skill_optimization":   {"type": "dict",  "label": "Skill Optimization",   "hint": "技能優化"},
    "skill_sharing":    {"type": "dict",       "label": "Skill Sharing",        "hint": "技能共享"},
    "skill_regression": {"type": "dict",       "label": "Skill Regression",     "hint": "技能退化偵測"},
  },
  "memory": {
    "memory_policy":    {"type": "dict",       "label": "Memory Policy",        "hint": "記憶體 Token 上限、摘要策略"},
    "prompt_layering":  {"type": "dict",       "label": "Prompt Layering",     "hint": "快取 TTL"},
  },
  "system": {
    "user_feedback":    {"type": "dict",       "label": "User Feedback",       "hint": "反饋權重、評論擷取"},
    "maintenance_cron":{"type": "dict",        "label": "Maintenance Cron",    "hint": "維護排程"},
    "git_audit_policy":{"type": "dict",        "label": "Git Audit Policy",    "hint": "Auto-rollback、Max Retries"},
  },
}


def _read_config() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _write_config(data: dict) -> None:
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False, default_flow_style=False)


@config_router.get("", response_model=ApiResponse)
def get_config(
    tab: str = Query(None, description="Filter by tab (model/agents/workflow/rag/skills/memory/system)"),
):
    """取得 config（含 schema），支援依 tab 過濾。"""
    cfg = _read_config()
    schema = CONFIG_SCHEMA

    if tab:
        schema = {tab: CONFIG_SCHEMA.get(tab, {})}
        cfg = {k: cfg.get(k) for k in CONFIG_SCHEMA.get(tab, {})}
        if tab == "agents":
            cfg = {"agents": cfg.get("agents", {})}

    return ApiResponse.ok({
        "config": cfg,
        "schema": schema,
        "tabs": CONFIG_TABS,
        "default_config": _read_config(),
    })


@config_router.get("/schema", response_model=ApiResponse)
def get_config_schema():
    """取得完整 schema（用於動態表單渲染）。"""
    return ApiResponse.ok({"schema": CONFIG_SCHEMA, "tabs": CONFIG_TABS})


@config_router.put("", response_model=ApiResponse)
def update_config(patch: dict = Body(...)):
    """部分更新 config（merge + write）。"""
    try:
        current = _read_config()
        merged = _deep_merge(current, patch)
        _write_config(merged)
        return ApiResponse.ok({"config": merged, "updated": True})
    except Exception as e:
        logger.error(f"Config update failed: {e}")
        return ApiResponse.err(f"更新失敗: {e}")


@config_router.post("/reset", response_model=ApiResponse)
def reset_config():
    """重置為空 config.yaml（備份原檔為 .bak）。"""
    try:
        if CONFIG_PATH.exists():
            bak = CONFIG_PATH.with_suffix(".yaml.bak")
            import shutil
            shutil.copy2(CONFIG_PATH, bak)
        _write_config({})
        return ApiResponse.ok({"reset": True, "backup": str(bak)})
    except Exception as e:
        return ApiResponse.err(f"重置失敗: {e}")


@config_router.get("/export", response_model=ApiResponse)
def export_config():
    """Export config as JSON."""
    cfg = _read_config()
    return ApiResponse.ok(cfg)


@config_router.post("/import", response_model=ApiResponse)
def import_config(data: dict = Body(...)):
    """Import config from JSON (validate + write)。"""
    if not isinstance(data, dict):
        return ApiResponse.err("Invalid config format")
    try:
        _write_config(data)
        return ApiResponse.ok({"imported": True})
    except Exception as e:
        return ApiResponse.err(f"Import 失敗: {e}")


def _deep_merge(base: dict, patch: dict) -> dict:
    result = base.copy()
    for k, v in patch.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


# ─── Workers router ────────────────────────────────────────────────────────────

import asyncio
from fastapi import WebSocket, WebSocketDisconnect

workers_router = APIRouter(prefix="/api/v1/workers", tags=["Workers"])


@workers_router.websocket("/stream")
async def worker_stream(websocket: WebSocket):
    token = websocket.query_params.get("token", "")
    from app import TOKEN_STORE
    if token not in TOKEN_STORE:
        await websocket.close(code=4001)
        return

    await websocket.accept()
    logger.info("Worker stream WebSocket connected")

    try:
        from engine.channels.worker_output import get_channel
        channel = get_channel()
        pubsub = channel.subscribe()
        if pubsub is None:
            await websocket.send_json({"type": "error", "message": "Worker output channel unavailable"})
            await websocket.close(code=1011)
            return

        loop = asyncio.get_event_loop()
        while True:
            msg = await loop.run_in_executor(None, lambda: pubsub.get_message(timeout=1.0))
            if msg is None:
                continue
            if msg["type"] != "message":
                continue
            import json as _json
            data = _json.loads(msg["data"])
            await websocket.send_json({"type": "worker_output", "data": data})

    except WebSocketDisconnect:
        logger.info("Worker stream WebSocket disconnected")
    except Exception as e:
        logger.warning(f"Worker stream error: {e}")
    finally:
        if pubsub:
            pubsub.unsubscribe()
            pubsub.close()


# ─── Kanban router ────────────────────────────────────────────────────────────

kanban_router = APIRouter(prefix="/api/v1/kanban", tags=["Kanban"])


@kanban_router.get("/tasks", response_model=ApiResponse)
def list_kanban_tasks(
    _=Depends(_verify_token),
    status: Optional[str] = Query(None),
    assignee: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    from engine.db.kanban_db import KanbanDB
    tasks, total = KanbanDB.list_tasks(status=status, assignee=assignee, limit=limit)
    return ApiResponse.ok({"tasks": tasks, "total": total}, {"total": total})


@kanban_router.put("/tasks/{task_id}", response_model=ApiResponse)
def update_kanban_task(
    task_id: str,
    _=Depends(_verify_token),
    status: Optional[str] = Body(None),
    title: Optional[str] = Body(None),
    assignee: Optional[str] = Body(None),
    priority: Optional[str] = Body(None),
    body: Optional[str] = Body(None),
):
    from engine.db.kanban_db import KanbanDB
    updates = {}
    if status is not None:
        updates["status"] = status
    if title is not None:
        updates["title"] = title
    if assignee is not None:
        updates["assignee"] = assignee
    if priority is not None:
        updates["priority"] = priority
    if body is not None:
        updates["body"] = body
    task = KanbanDB.update_task(task_id, **updates)
    if not task:
        return ApiResponse.err("Task not found")
    return ApiResponse.ok(task)


@kanban_router.post("/tasks", response_model=ApiResponse)
def create_kanban_task(
    _=Depends(_verify_token),
    task_id: str = Body(...),
    title: str = Body(...),
    body: str = Body(""),
    assignee: str = Body(""),
    status: str = Body("pending"),
    priority: str = Body("medium"),
):
    from engine.db.kanban_db import KanbanDB
    task = KanbanDB.create_task(
        id=task_id, title=title, body=body,
        assignee=assignee, status=status, priority=priority,
    )
    return ApiResponse.ok(task)


@kanban_router.get("/tasks/{task_id}", response_model=ApiResponse)
def get_kanban_task(task_id: str, _=Depends(_verify_token)):
    from engine.db.kanban_db import KanbanDB
    task = KanbanDB.get_task(task_id)
    if not task:
        return ApiResponse.err("Task not found")
    return ApiResponse.ok(task)


@kanban_router.delete("/tasks/{task_id}", response_model=ApiResponse)
def delete_kanban_task(task_id: str, _=Depends(_verify_token)):
    from engine.db.kanban_db import KanbanDB
    deleted = KanbanDB.delete_task(task_id)
    if not deleted:
        return ApiResponse.err("Task not found")
    return ApiResponse.ok({"deleted": True})


@kanban_router.post("/tasks/{task_id}/comments", response_model=ApiResponse)
def add_kanban_comment(
    task_id: str,
    _=Depends(_verify_token),
    author: str = Body("user"),
    body: str = Body(...),
):
    from engine.db.kanban_db import KanbanDB
    KanbanDB.add_comment(task_id, author, body)
    return ApiResponse.ok({"task_id": task_id, "author": author, "body": body})


@kanban_router.get("/tasks/{task_id}/comments", response_model=ApiResponse)
def get_kanban_comments(task_id: str, _=Depends(_verify_token)):
    from engine.db.kanban_db import KanbanDB
    comments = KanbanDB.get_comments(task_id)
    return ApiResponse.ok(comments)


@kanban_router.post("/tasks/{task_id}/link", response_model=ApiResponse)
def link_kanban_tasks(
    task_id: str,
    _=Depends(_verify_token),
    child_id: str = Body(...),
):
    from engine.db.kanban_db import KanbanDB
    ok = KanbanDB.link_tasks(task_id, child_id)
    if not ok:
        return ApiResponse.err("Cycle detected or invalid link")
    return ApiResponse.ok({"parent_id": task_id, "child_id": child_id})


@kanban_router.post("/tasks/{task_id}/unlink", response_model=ApiResponse)
def unlink_kanban_tasks(
    task_id: str,
    _=Depends(_verify_token),
    child_id: str = Body(...),
):
    from engine.db.kanban_db import KanbanDB
    KanbanDB.unlink_tasks(task_id, child_id)
    return ApiResponse.ok({"parent_id": task_id, "child_id": child_id, "unlinked": True})


@kanban_router.get("/tasks/{task_id}/children", response_model=ApiResponse)
def get_kanban_children(task_id: str, _=Depends(_verify_token)):
    from engine.db.kanban_db import KanbanDB
    children = KanbanDB.get_children(task_id)
    return ApiResponse.ok(children)


@kanban_router.get("/tasks/{task_id}/parents", response_model=ApiResponse)
def get_kanban_parents(task_id: str, _=Depends(_verify_token)):
    from engine.db.kanban_db import KanbanDB
    parents = KanbanDB.get_parents(task_id)
    return ApiResponse.ok(parents)


@kanban_router.get("/progress", response_model=ApiResponse)
def get_kanban_progress(_=Depends(_verify_token), ids: str = Query("")):
    from engine.db.kanban_db import KanbanDB
    task_ids = [t.strip() for t in ids.split(",") if t.strip()]
    result = {}
    for tid in task_ids:
        children = KanbanDB.get_children(tid)
        total = len(children)
        done = sum(1 for c in children if c.get("status") == "done")
        result[tid] = {"done": done, "total": total}
    return ApiResponse.ok(result)


@kanban_router.post("/promote", response_model=ApiResponse)
def promote_kanban_tasks(_=Depends(_verify_token)):
    from engine.db.kanban_db import KanbanDB
    promoted = KanbanDB.promote_ready_tasks()
    return ApiResponse.ok({"promoted": promoted})


@kanban_router.get("/tasks/{task_id}/history", response_model=ApiResponse)
def get_kanban_task_history(task_id: str, _=Depends(_verify_token)):
    from engine.db.kanban_db import KanbanDB
    runs = KanbanDB.get_task_runs(task_id)
    return ApiResponse.ok(runs)


@kanban_router.post("/tasks/{task_id}/decompose", response_model=ApiResponse)
def decompose_kanban_task(task_id: str, _=Depends(_verify_token)):
    """將 triage 任務自動分解為子任務 DAG。"""
    from engine.skills.kanban_decomposer import decompose_task
    result = decompose_task(task_id)
    if "error" in result:
        return ApiResponse.err(result["error"])
    return ApiResponse.ok(result)


@kanban_router.post("/tasks/{task_id}/specify", response_model=ApiResponse)
def specify_kanban_task(task_id: str, _=Depends(_verify_token)):
    """使用 LLM 完善單一任務的規格。"""
    from engine.skills.kanban_decomposer import specify_task
    result = specify_task(task_id)
    if "error" in result:
        return ApiResponse.err(result["error"])
    return ApiResponse.ok(result)


@kanban_router.get("/tasks/{task_id}/log", response_model=ApiResponse)
def get_task_log(task_id: str, _=Depends(_verify_token), tail: int = Query(50, ge=1, le=5000)):
    """取得任務的 log 檔案內容（支援 ?tail=N 取最後 N 行）。"""
    from engine.db.task_logger import read_tail
    entries = read_tail(task_id, tail=tail)
    return ApiResponse.ok({"task_id": task_id, "entries": entries, "count": len(entries)})


# ─── Analytics router ───────────────────────────────────────────────────────────

analytics_router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics"])


@analytics_router.get("/sessions", response_model=ApiResponse)
def get_session_analytics(_=Depends(_verify_token), days: int = Query(30, ge=1, le=365)):
    """取得 session 使用量與成本統計分析。"""
    from analytics_engine import compute_session_analytics
    result = compute_session_analytics(days=days)
    return ApiResponse.ok(result)


@kanban_router.get("/tasks/{task_id}/log/stream")
async def stream_task_log(task_id: str, token: str = Query("")):
    """SSE streaming：即時 tail -f 任務 log（token 透過 query param 傳遞以支援 EventSource）。"""
    from app import TOKEN_STORE
    if not token or token not in TOKEN_STORE:
        raise HTTPException(status_code=401, detail="未授權")
    from engine.db.task_logger import stream
    return StreamingResponse(stream(task_id), media_type="text/event-stream")