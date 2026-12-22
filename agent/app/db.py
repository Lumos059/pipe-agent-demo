"""智能体本地存储（SQLite，stdlib，零依赖）。

定位：只存**交互数据**——会话状态、每一轮问答、生成的报告快照。
业务台账/评分仍在 Java，不在此处落库（避免两套真值）。
"""
import json
import os
import sqlite3
import threading
import time

from . import config

_LOCK = threading.Lock()
_CONN: sqlite3.Connection | None = None


def now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    global _CONN
    if _CONN is None:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        _CONN = sqlite3.connect(os.path.join(config.DATA_DIR, "agent.db"), check_same_thread=False)
        _CONN.row_factory = sqlite3.Row
        _CONN.execute("PRAGMA journal_mode=WAL")
        _init(_CONN)
    return _CONN


def _init(conn: sqlite3.Connection):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS sessions (
        id            TEXT PRIMARY KEY,
        user_id       TEXT NOT NULL DEFAULT 'demo',
        title         TEXT,
        step          TEXT,
        state_json    TEXT,
        summary       TEXT,
        last_intent   TEXT,
        message_count INTEGER NOT NULL DEFAULT 0,
        created_at    TEXT,
        updated_at    TEXT
    );
    CREATE TABLE IF NOT EXISTS messages (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id   TEXT NOT NULL,
        role         TEXT NOT NULL,
        text         TEXT,
        intent       TEXT,
        payload_json TEXT,
        created_at   TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_msg_session ON messages(session_id, id);
    CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id, updated_at);
    """)
    # 清理"只建了会话、一句话没说"的空记录（页面每次加载都会建一个）
    conn.execute("DELETE FROM messages WHERE session_id IN "
                 "(SELECT id FROM sessions WHERE message_count = 0)")
    conn.execute("DELETE FROM sessions WHERE message_count = 0")
    conn.commit()


# ------------------------------------------------------------------ 会话
def upsert_session(s: dict):
    conn = connect()
    with _LOCK:
        conn.execute("""
        INSERT INTO sessions(id, user_id, title, step, state_json, summary, last_intent,
                             message_count, created_at, updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(id) DO UPDATE SET
            title=excluded.title, step=excluded.step, state_json=excluded.state_json,
            summary=excluded.summary, last_intent=excluded.last_intent,
            updated_at=excluded.updated_at
        """, (
            s["session_id"], s.get("user_id", "demo"), s.get("title"), s.get("step"),
            json.dumps(s, ensure_ascii=False), s.get("summary"), s.get("last_intent"),
            s.get("message_count", 0), s.get("created_at") or now(), now()))
        conn.commit()


def get_state(session_id: str) -> dict | None:
    conn = connect()
    with _LOCK:
        row = conn.execute("SELECT state_json FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return json.loads(row["state_json"]) if row else None


def list_sessions(user_id: str = "demo", limit: int = 30) -> list[dict]:
    conn = connect()
    with _LOCK:
        rows = conn.execute("""
            SELECT id, title, step, summary, last_intent, message_count, created_at, updated_at
            FROM sessions WHERE user_id = ? AND message_count > 0
            ORDER BY updated_at DESC LIMIT ?
        """, (user_id, limit)).fetchall()
    return [dict(r) for r in rows]


def delete_empty_sessions(user_id: str = "demo"):
    """清理「空对话」：进去没说话就退出的会话（message_count = 0）。"""
    conn = connect()
    with _LOCK:
        conn.execute("DELETE FROM messages WHERE session_id IN "
                     "(SELECT id FROM sessions WHERE user_id = ? AND message_count = 0)", (user_id,))
        conn.execute("DELETE FROM sessions WHERE user_id = ? AND message_count = 0", (user_id,))
        conn.commit()


def delete_session(session_id: str):
    conn = connect()
    with _LOCK:
        conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()


def rename_session(session_id: str, title: str):
    conn = connect()
    with _LOCK:
        conn.execute("UPDATE sessions SET title = ? WHERE id = ?", (title[:60], session_id))
        conn.commit()


# ------------------------------------------------------------------ 消息
def add_message(session_id: str, role: str, text: str, intent: str | None = None,
                payload: dict | None = None) -> int:
    conn = connect()
    with _LOCK:
        cur = conn.execute("""
            INSERT INTO messages(session_id, role, text, intent, payload_json, created_at)
            VALUES(?,?,?,?,?,?)
        """, (session_id, role, text, intent,
              json.dumps(payload, ensure_ascii=False) if payload else None, now()))
        conn.execute("UPDATE sessions SET message_count = message_count + 1, updated_at = ? WHERE id = ?",
                     (now(), session_id))
        conn.commit()
        return cur.lastrowid


def list_messages(session_id: str, limit: int = 200) -> list[dict]:
    conn = connect()
    with _LOCK:
        rows = conn.execute("""
            SELECT id, role, text, intent, payload_json, created_at
            FROM messages WHERE session_id = ? ORDER BY id ASC LIMIT ?
        """, (session_id, limit)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json")) if d.get("payload_json") else None
        out.append(d)
    return out


def list_recent_messages(session_id: str, limit: int = 20) -> list[dict]:
    """读取最近消息，并按对话顺序返回。"""
    conn = connect()
    with _LOCK:
        rows = conn.execute("""
            SELECT id, role, text, intent, payload_json, created_at
            FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?
        """, (session_id, limit)).fetchall()
    out = []
    for r in reversed(rows):
        d = dict(r)
        d["payload"] = json.loads(d.pop("payload_json")) if d.get("payload_json") else None
        out.append(d)
    return out
