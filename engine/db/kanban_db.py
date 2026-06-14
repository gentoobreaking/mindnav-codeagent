import sqlite3
import os
import re
import json
import logging
import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent.parent.parent / "data" / "kanban" / "kanban.db"


def get_db_connection():
    os.makedirs(DB_PATH.parent, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        body TEXT,
        assignee TEXT,
        status TEXT DEFAULT 'pending',
        priority TEXT DEFAULT 'medium',
        tenant TEXT,
        workspace TEXT,
        idempotency_key TEXT,
        created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        result TEXT,
        failure_count INTEGER DEFAULT 0,
        max_runtime INTEGER DEFAULT 3600
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS task_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id TEXT,
        worker_id TEXT,
        pid INTEGER,
        status TEXT,
        started TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        ended TIMESTAMP,
        error TEXT,
        FOREIGN KEY(task_id) REFERENCES tasks(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS workers (
        id TEXT PRIMARY KEY,
        hostname TEXT,
        pid INTEGER,
        last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT DEFAULT 'active'
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS task_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id TEXT,
        kind TEXT,
        actor TEXT,
        body TEXT,
        created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(task_id) REFERENCES tasks(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS task_comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id TEXT,
        author TEXT,
        body TEXT,
        created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(task_id) REFERENCES tasks(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS task_links (
        parent_id TEXT NOT NULL,
        child_id TEXT NOT NULL,
        PRIMARY KEY (parent_id, child_id),
        FOREIGN KEY(parent_id) REFERENCES tasks(id),
        FOREIGN KEY(child_id) REFERENCES tasks(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS workspaces (
        task_id TEXT,
        kind TEXT,
        path TEXT,
        PRIMARY KEY (task_id, kind),
        FOREIGN KEY(task_id) REFERENCES tasks(id)
    )
    """)

    conn.commit()
    conn.close()
    logger.info(f"Kanban DB initialized: {DB_PATH}")


class KanbanDB:

    # ── Worker lifecycle (existing, unchanged) ──────────────────────────────────

    @staticmethod
    def register_worker(worker_id: str, hostname: str, pid: int):
        conn = get_db_connection()
        conn.execute("""
            INSERT OR REPLACE INTO workers (id, hostname, pid, last_seen, status)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP, 'active')
        """, (worker_id, hostname, pid))
        conn.commit()
        conn.close()

    @staticmethod
    def heartbeat_worker(worker_id: str):
        conn = get_db_connection()
        conn.execute("UPDATE workers SET last_seen = CURRENT_TIMESTAMP WHERE id = ?", (worker_id,))
        conn.commit()
        conn.close()

    @staticmethod
    def start_task_run(task_id: str, worker_id: str, pid: int) -> int:
        conn = get_db_connection()
        conn.execute("INSERT OR IGNORE INTO tasks (id, title, status) VALUES (?, ?, 'running')", (task_id, task_id))
        conn.execute("UPDATE tasks SET status = 'running', updated = CURRENT_TIMESTAMP WHERE id = ?", (task_id,))
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO task_runs (task_id, worker_id, pid, status, started)
            VALUES (?, ?, ?, 'started', CURRENT_TIMESTAMP)
        """, (task_id, worker_id, pid))
        run_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return run_id

    @staticmethod
    def end_task_run(run_id: int, status: str, error: str = None):
        conn = get_db_connection()
        conn.execute("""
            UPDATE task_runs SET status = ?, ended = CURRENT_TIMESTAMP, error = ?
            WHERE id = ?
        """, (status, error, run_id))
        row = conn.execute("SELECT task_id FROM task_runs WHERE id = ?", (run_id,)).fetchone()
        if row:
            task_id = row["task_id"]
            if status == "completed":
                conn.execute("UPDATE tasks SET status = 'done', failure_count = 0, updated = CURRENT_TIMESTAMP WHERE id = ?", (task_id,))
            else:
                conn.execute("UPDATE tasks SET status = 'blocked', failure_count = failure_count + 1, updated = CURRENT_TIMESTAMP WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()

    @staticmethod
    def get_stalled_tasks(heartbeat_timeout_sec: int = 60) -> List[Dict]:
        conn = get_db_connection()
        rows = conn.execute("""
            SELECT tr.id as run_id, tr.task_id, tr.worker_id, t.max_runtime, tr.started
            FROM task_runs tr
            JOIN tasks t ON tr.task_id = t.id
            JOIN workers w ON tr.worker_id = w.id
            WHERE t.status = 'running' AND tr.status = 'started'
            AND (
                strftime('%%s', 'now') - strftime('%%s', w.last_seen) > ?
                OR
                strftime('%%s', 'now') - strftime('%%s', tr.started) > t.max_runtime
            )
        """, (heartbeat_timeout_sec,)).fetchall()
        result = [dict(r) for r in rows]
        conn.close()
        return result

    @staticmethod
    def reclaim_task(run_id: int, reason: str):
        conn = get_db_connection()
        row = conn.execute("SELECT task_id FROM task_runs WHERE id = ?", (run_id,)).fetchone()
        if row:
            task_id = row["task_id"]
            conn.execute("""
                UPDATE task_runs SET status = ?, ended = CURRENT_TIMESTAMP, error = ?
                WHERE id = ?
            """, (reason, reason, run_id))
            conn.execute("""
                UPDATE tasks SET status = 'ready', updated = CURRENT_TIMESTAMP,
                failure_count = failure_count + 1 WHERE id = ?
            """, (task_id,))
            task = conn.execute("SELECT failure_count FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if task and task["failure_count"] >= 3:
                conn.execute("UPDATE tasks SET status = 'blocked' WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()

    # ── Task CRUD ──────────────────────────────────────────────────────────────

    @staticmethod
    def create_task(id: str, title: str, **kwargs) -> Dict:
        conn = get_db_connection()
        body = kwargs.pop("body", None)
        assignee = kwargs.pop("assignee", None)
        status = kwargs.pop("status", "pending")
        priority = kwargs.pop("priority", "medium")
        tenant = kwargs.pop("tenant", None)
        workspace = kwargs.pop("workspace", None)
        idempotency_key = kwargs.pop("idempotency_key", None)
        result = kwargs.pop("result", None)
        max_runtime = kwargs.pop("max_runtime", 3600)
        conn.execute("""
            INSERT OR IGNORE INTO tasks
                (id, title, body, assignee, status, priority, tenant, workspace,
                 idempotency_key, result, max_runtime, created, updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """, (id, title, body, assignee, status, priority, tenant, workspace,
              idempotency_key, result, max_runtime))
        conn.commit()
        task = dict(conn.execute("SELECT * FROM tasks WHERE id = ?", (id,)).fetchone())
        conn.close()
        return task

    @staticmethod
    def get_task(task_id: str) -> Optional[Dict]:
        conn = get_db_connection()
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        conn.close()
        return dict(row) if row else None

    @staticmethod
    def update_task(task_id: str, **kwargs) -> Optional[Dict]:
        conn = get_db_connection()
        existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not existing:
            conn.close()
            return None
        allowed = {"title", "body", "assignee", "status", "priority",
                   "tenant", "workspace", "idempotency_key", "result", "max_runtime"}
        fields = {}
        for k, v in kwargs.items():
            if k in allowed:
                fields[k] = v
        if not fields:
            conn.close()
            return dict(existing)
        fields["updated"] = datetime.datetime.now().isoformat()
        set_clause = ", ".join(f"{k} = ?" for k in fields)
        values = list(fields.values()) + [task_id]
        conn.execute(f"UPDATE tasks SET {set_clause} WHERE id = ?", values)
        conn.commit()
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        conn.close()
        return dict(row)

    @staticmethod
    def delete_task(task_id: str) -> bool:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM task_events WHERE task_id = ?", (task_id,))
        cursor.execute("DELETE FROM task_comments WHERE task_id = ?", (task_id,))
        cursor.execute("DELETE FROM task_links WHERE parent_id = ? OR child_id = ?", (task_id, task_id))
        cursor.execute("DELETE FROM workspaces WHERE task_id = ?", (task_id,))
        cursor.execute("DELETE FROM task_runs WHERE task_id = ?", (task_id,))
        cursor.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        deleted = cursor.rowcount > 0
        conn.close()
        return deleted

    @staticmethod
    def list_tasks(status: Optional[str] = None,
                   assignee: Optional[str] = None,
                   priority: Optional[str] = None,
                   limit: int = 100,
                   offset: int = 0) -> Tuple[List[Dict], int]:
        conn = get_db_connection()
        conditions = []
        params = []
        if status:
            conditions.append("status = ?")
            params.append(status)
        if assignee:
            conditions.append("assignee = ?")
            params.append(assignee)
        if priority:
            conditions.append("priority = ?")
            params.append(priority)
        where = " AND ".join(conditions) if conditions else "1=1"
        total = conn.execute(f"SELECT COUNT(*) FROM tasks WHERE {where}", params).fetchone()[0]
        rows = conn.execute(
            f"SELECT * FROM tasks WHERE {where} ORDER BY updated DESC LIMIT ? OFFSET ?",
            params + [limit, offset]
        ).fetchall()
        conn.close()
        return [dict(r) for r in rows], total

    # ── Task Runs ───────────────────────────────────────────────────────────

    @staticmethod
    def get_task_runs(task_id: str, limit: int = 20) -> List[Dict]:
        conn = get_db_connection()
        rows = conn.execute("""
            SELECT id, task_id, worker_id, pid, status, started, ended, error
            FROM task_runs WHERE task_id = ?
            ORDER BY started DESC LIMIT ?
        """, (task_id, limit)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # ── Task Events ──────────────────────────────────────────────────────────

    @staticmethod
    def add_event(task_id: str, kind: str, actor: str, body: str = None):
        conn = get_db_connection()
        conn.execute("""
            INSERT INTO task_events (task_id, kind, actor, body)
            VALUES (?, ?, ?, ?)
        """, (task_id, kind, actor, body))
        conn.commit()
        conn.close()

    @staticmethod
    def get_events(task_id: str, limit: int = 50) -> List[Dict]:
        conn = get_db_connection()
        rows = conn.execute("""
            SELECT * FROM task_events WHERE task_id = ?
            ORDER BY created DESC LIMIT ?
        """, (task_id, limit)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # ── Task Comments ─────────────────────────────────────────────────────────

    @staticmethod
    def add_comment(task_id: str, author: str, body: str):
        conn = get_db_connection()
        conn.execute("""
            INSERT INTO task_comments (task_id, author, body)
            VALUES (?, ?, ?)
        """, (task_id, author, body))
        conn.commit()
        conn.close()

    @staticmethod
    def get_comments(task_id: str) -> List[Dict]:
        conn = get_db_connection()
        rows = conn.execute("""
            SELECT * FROM task_comments WHERE task_id = ?
            ORDER BY created ASC
        """, (task_id,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    # ── Task Links (DAG) ─────────────────────────────────────────────────────

    @staticmethod
    def _would_create_cycle(parent_id: str, child_id: str) -> bool:
        conn = get_db_connection()
        visited = set()

        def ancestors(task_id: str):
            if task_id in visited:
                return
            visited.add(task_id)
            rows = conn.execute(
                "SELECT parent_id FROM task_links WHERE child_id = ?", (task_id,)
            ).fetchall()
            for r in rows:
                ancestors(r["parent_id"])

        try:
            ancestors(child_id)
        finally:
            conn.close()

        return parent_id in visited

    @staticmethod
    def link_tasks(parent_id: str, child_id: str) -> bool:
        if parent_id == child_id:
            logger.warning(f"Cannot link task to itself: {parent_id}")
            return False
        if KanbanDB._would_create_cycle(parent_id, child_id):
            logger.warning(f"Link would create a cycle: {parent_id} -> {child_id}")
            return False
        conn = get_db_connection()
        conn.execute("""
            INSERT OR IGNORE INTO task_links (parent_id, child_id)
            VALUES (?, ?)
        """, (parent_id, child_id))
        conn.commit()
        conn.close()
        KanbanDB.add_event(child_id, "linked", "system", f"Parent task {parent_id} added")
        return True

    @staticmethod
    def unlink_tasks(parent_id: str, child_id: str):
        conn = get_db_connection()
        conn.execute("DELETE FROM task_links WHERE parent_id = ? AND child_id = ?",
                     (parent_id, child_id))
        conn.commit()
        conn.close()

    @staticmethod
    def get_children(task_id: str) -> List[Dict]:
        conn = get_db_connection()
        rows = conn.execute("""
            SELECT t.* FROM tasks t
            JOIN task_links l ON t.id = l.child_id
            WHERE l.parent_id = ?
            ORDER BY t.created ASC
        """, (task_id,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_parents(task_id: str) -> List[Dict]:
        conn = get_db_connection()
        rows = conn.execute("""
            SELECT t.* FROM tasks t
            JOIN task_links l ON t.id = l.parent_id
            WHERE l.child_id = ?
            ORDER BY t.created ASC
        """, (task_id,)).fetchall()
        conn.close()
        return [dict(r) for r in rows]

    @staticmethod
    def get_parent_ids(task_id: str) -> List[str]:
        conn = get_db_connection()
        rows = conn.execute(
            "SELECT parent_id FROM task_links WHERE child_id = ?", (task_id,)
        ).fetchall()
        conn.close()
        return [r["parent_id"] for r in rows]

    # ── Auto-promote ─────────────────────────────────────────────────────────

    @staticmethod
    def promote_ready_tasks() -> int:
        conn = get_db_connection()
        todo_rows = conn.execute(
            "SELECT id FROM tasks WHERE status = 'todo'"
        ).fetchall()
        promoted = 0
        for row in todo_rows:
            tid = row["id"]
            parent_ids = [
                r["parent_id"] for r in conn.execute(
                    "SELECT parent_id FROM task_links WHERE child_id = ?", (tid,)
                ).fetchall()
            ]
            if not parent_ids:
                continue
            all_done = True
            for pid in parent_ids:
                p = conn.execute(
                    "SELECT status FROM tasks WHERE id = ?", (pid,)
                ).fetchone()
                if not p or p["status"] != "done":
                    all_done = False
                    break
            if all_done:
                conn.execute(
                    "UPDATE tasks SET status = 'ready', updated = CURRENT_TIMESTAMP WHERE id = ?",
                    (tid,)
                )
                conn.execute("""
                    INSERT INTO task_events (task_id, kind, actor, body)
                    VALUES (?, 'promoted', 'system', 'All parents done → auto-promoted to ready')
                """, (tid,))
                promoted += 1
        conn.commit()
        conn.close()
        if promoted:
            logger.info(f"Auto-promoted {promoted} tasks todo → ready")
        return promoted

    # ── Workspaces ────────────────────────────────────────────────────────────

    @staticmethod
    def set_workspace(task_id: str, kind: str, path: str):
        conn = get_db_connection()
        conn.execute("""
            INSERT OR REPLACE INTO workspaces (task_id, kind, path)
            VALUES (?, ?, ?)
        """, (task_id, kind, path))
        conn.commit()
        conn.close()

    @staticmethod
    def get_workspace(task_id: str) -> Optional[Dict]:
        conn = get_db_connection()
        row = conn.execute("SELECT * FROM workspaces WHERE task_id = ?", (task_id,)).fetchone()
        conn.close()
        return dict(row) if row else None

    # ── Worker Context ────────────────────────────────────────────────────────

    @staticmethod
    def get_worker_context(task_id: str) -> Dict:
        conn = get_db_connection()
        task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not task:
            conn.close()
            return {"task_id": task_id, "error": "task not found"}
        task_dict = dict(task)
        runs = [dict(r) for r in conn.execute(
            "SELECT * FROM task_runs WHERE task_id = ? ORDER BY started DESC LIMIT 10",
            (task_id,)).fetchall()]
        events = [dict(r) for r in conn.execute(
            "SELECT * FROM task_events WHERE task_id = ? ORDER BY created DESC LIMIT 20",
            (task_id,)).fetchall()]
        comments = [dict(r) for r in conn.execute(
            "SELECT * FROM task_comments WHERE task_id = ? ORDER BY created ASC",
            (task_id,)).fetchall()]
        children = [dict(r) for r in conn.execute(
            "SELECT t.id, t.title, t.status FROM tasks t JOIN task_links l ON t.id = l.child_id WHERE l.parent_id = ?",
            (task_id,)).fetchall()]
        workspace = conn.execute(
            "SELECT * FROM workspaces WHERE task_id = ?", (task_id,)).fetchone()
        conn.close()
        return {
            "task": task_dict,
            "runs": runs,
            "events": events,
            "comments": comments,
            "children": children,
            "workspace": dict(workspace) if workspace else None,
        }

    # ── Dual-read: SQLite + Markdown ──────────────────────────────────────────

    @staticmethod
    def _parse_markdown_task(filepath: str) -> Optional[Dict]:
        try:
            with open(filepath, encoding="utf-8") as f:
                raw = f.read()
        except (FileNotFoundError, IOError):
            return None
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)", raw, re.DOTALL)
        if not m:
            return None
        frontmatter_raw = m.group(1)
        body = m.group(2).strip()
        fm = {}
        for line in frontmatter_raw.splitlines():
            line = line.strip()
            if ":" in line:
                key, _, val = line.partition(":")
                fm[key.strip()] = val.strip()
        title = fm.get("title", Path(filepath).stem)
        task_id = Path(filepath).stem.split("-")[0] if Path(filepath).stem.startswith("T") else Path(filepath).stem
        return {
            "id": task_id,
            "title": title,
            "body": body,
            "assignee": fm.get("assignee", ""),
            "status": fm.get("status", "pending"),
            "priority": fm.get("priority", "medium"),
            "created": fm.get("created", ""),
            "updated": fm.get("updated", ""),
            "_source": "markdown",
            "_filepath": filepath,
        }

    @staticmethod
    def sync_from_markdown(task_id: str, project_slug: str) -> Optional[Dict]:
        from engine.project_registry import get_project
        project = get_project(project_slug)
        if not project:
            logger.warning(f"Project {project_slug} not found")
            return None
        tasks_dir = project.get("tasks_dir", os.path.expanduser(f"~/Tasks/{project_slug}/tasks"))
        found = None
        for fp in Path(tasks_dir).glob("T*.md"):
            md_task = KanbanDB._parse_markdown_task(str(fp))
            if md_task and md_task["id"] == task_id:
                found = md_task
                break
        if not found:
            logger.info(f"Task {task_id} not found in markdown for {project_slug}")
            return None
        conn = get_db_connection()
        conn.execute("""
            INSERT OR REPLACE INTO tasks
                (id, title, body, assignee, status, priority, created, updated)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (found["id"], found["title"], found["body"], found["assignee"],
              found["status"], found["priority"], found["created"], found["updated"]))
        conn.commit()
        conn.close()
        logger.info(f"Synced task {task_id} from markdown to SQLite")
        return found

    @staticmethod
    def get_task_dual(task_id: str, project_slug: Optional[str] = None) -> Optional[Dict]:
        task = KanbanDB.get_task(task_id)
        if task:
            task["_source"] = "sqlite"
            return task
        if project_slug:
            return KanbanDB.sync_from_markdown(task_id, project_slug)
        return None

    @staticmethod
    def list_markdown_tasks(project_slug: str) -> List[Dict]:
        from engine.project_registry import get_project
        project = get_project(project_slug)
        if not project:
            return []
        tasks_dir = project.get("tasks_dir", os.path.expanduser(f"~/Tasks/{project_slug}/tasks"))
        results = []
        for fp in sorted(Path(tasks_dir).glob("T*.md")):
            md = KanbanDB._parse_markdown_task(str(fp))
            if md:
                results.append(md)
        return results

    @staticmethod
    def migrate_project_to_sqlite(project_slug: str) -> int:
        count = 0
        for md_task in KanbanDB.list_markdown_tasks(project_slug):
            conn = get_db_connection()
            conn.execute("""
                INSERT OR REPLACE INTO tasks
                    (id, title, body, assignee, status, priority, created, updated)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (md_task["id"], md_task["title"], md_task["body"],
                  md_task["assignee"], md_task["status"], md_task["priority"],
                  md_task["created"], md_task["updated"]))
            conn.commit()
            conn.close()
            count += 1
        logger.info(f"Migrated {count} tasks from {project_slug} markdown to SQLite")
        return count


if __name__ == "__main__":
    init_db()
