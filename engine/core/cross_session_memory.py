import os
import json
import sqlite3
import logging
import threading
from typing import List, Dict, Any
from engine.config_loader import ConfigLoader

logger = logging.getLogger(__name__)

MEMORY_DB_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data"
)
MEMORY_DB_PATH = os.path.join(MEMORY_DB_DIR, "cross_session_memory.db")


class CrossSessionMemory:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        policy = ConfigLoader.load_config().get("memory_policy", {}).get("cross_session_memory", {})
        self.enabled = policy.get("enabled", True)
        self.max_results = policy.get("max_search_results", 3)
        os.makedirs(MEMORY_DB_DIR, exist_ok=True)
        self._init_db()

    def _init_db(self):
        self.conn = sqlite3.connect(MEMORY_DB_PATH, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS session_memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                thread_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                overview TEXT,
                decisions TEXT,
                outcomes TEXT,
                tech_choices TEXT,
                pending TEXT,
                full_text TEXT NOT NULL
            )
        """)
        self.conn.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS session_memories_fts
            USING fts5(full_text, overview, content=session_memories, content_rowid=id)
        """)
        self.conn.execute("""
            CREATE TRIGGER IF NOT EXISTS session_memories_ai AFTER INSERT ON session_memories
            BEGIN
                INSERT INTO session_memories_fts(rowid, full_text, overview)
                VALUES (new.id, new.full_text, new.overview);
            END
        """)
        self.conn.commit()

    def index(self, summary: Dict[str, Any], thread_id: str):
        if not self.enabled or not summary:
            return
        overview = summary.get("overview", "")
        decisions = "\n".join(summary.get("decisions", []))
        outcomes = "\n".join(summary.get("outcomes", []))
        tech = "\n".join(summary.get("tech_choices", []))
        pending = "\n".join(summary.get("pending", []))
        full_text = f"{overview}\n{decisions}\n{outcomes}\n{tech}\n{pending}"

        self.conn.execute(
            """INSERT INTO session_memories (thread_id, timestamp, overview, decisions, outcomes, tech_choices, pending, full_text)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (thread_id, summary.get("timestamp", ""), overview, decisions, outcomes, tech, pending, full_text)
        )
        self.conn.commit()
        logger.info(f"Cross-session memory indexed for thread {thread_id}")

    def search(self, query: str, k: int = None) -> List[Dict[str, Any]]:
        k = k or self.max_results
        if not self.enabled or not query:
            return []
        results = self._fts_search(query, k)
        if results:
            return results
        return self._like_search(query, k)

    def _fts_search(self, query: str, k: int) -> List[Dict[str, Any]]:
        terms = [w for w in query.split() if len(w) > 1]
        if not terms:
            return []
        safe_query = " OR ".join(
            f'"{w}"' if " " not in w else w
            for w in terms[:10]
        )
        try:
            cursor = self.conn.execute(
                """SELECT m.overview, m.decisions, m.outcomes, m.tech_choices, m.pending
                   FROM session_memories_fts f
                   JOIN session_memories m ON f.rowid = m.id
                   WHERE session_memories_fts MATCH ?
                   ORDER BY rank
                   LIMIT ?""",
                (safe_query, k)
            )
            return self._rows_to_dicts(cursor.fetchall())
        except Exception as e:
            logger.debug(f"FTS5 failed (query={safe_query}): {e}")
            return []

    def _like_search(self, query: str, k: int) -> List[Dict[str, Any]]:
        cursor = self.conn.execute(
            """SELECT overview, decisions, outcomes, tech_choices, pending
               FROM session_memories
               WHERE full_text LIKE ? OR overview LIKE ?
               LIMIT ?""",
            (f"%{query}%", f"%{query}%", k)
        )
        return self._rows_to_dicts(cursor.fetchall())

    def _rows_to_dicts(self, rows) -> List[Dict[str, Any]]:
        return [
            {
                "overview": r[0] or "",
                "decisions": r[1] or "",
                "outcomes": r[2] or "",
                "tech_choices": r[3] or "",
                "pending": r[4] or "",
            }
            for r in rows
        ]

    def format_context(self, results: List[Dict[str, Any]]) -> str:
        if not results:
            return ""
        lines = ["<memory-context>"]
        lines.append("以下為過往相關 session 的記憶，僅供參考，不是新的用戶輸入：")
        lines.append("")
        for i, r in enumerate(results, 1):
            lines.append(f"[#{i}] {r['overview']}")
            if r["decisions"]:
                lines.append(f"    決策: {r['decisions'][:200]}")
            if r["outcomes"]:
                lines.append(f"    成果: {r['outcomes'][:200]}")
            if r["pending"]:
                lines.append(f"    待辦: {r['pending'][:200]}")
            lines.append("")
        lines.append("</memory-context>")
        return "\n".join(lines)

    def close(self):
        self.conn.close()
