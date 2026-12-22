"""会话状态：引导型智能体的"记忆"。

- 会话状态（step / 当前管段 / 已填项 / 游标）落 SQLite，进程重启不丢；
- 每一轮问答另存 messages 表，支持"历史会话列表 + 回看 + 接着聊"；
- 只存交互数据，业务真值仍在 Java。
"""
import time
import uuid

from . import db


def new_session(user_id: str = "demo", project: dict | None = None, batch: dict | None = None) -> dict:
    return {
        "session_id": uuid.uuid4().hex[:12],
        "user_id": user_id,
        "title": None,
        "summary": None,
        "last_intent": None,
        "message_count": 0,
        "created_at": db.now(),
        "step": "IDLE",          # IDLE / S1_PICK_SEGMENT / S2_FILL / S3_SUBMIT / S4_DONE
        "project": project,      # {id, name}
        "batch": batch,          # {id, batchNo}
        "segment": None,         # {id, code, name}
        "standard": None,        # 表单 schema 快照
        "catalog_std": None,     # 问答用的标准快照
        "items": [],             # 扁平化细项
        "cursor": 0,
        "values": {},            # itemCode -> {source, value, missing}
        "last_result": None,
        "last_report": None,     # 最近生成的报告（供"播报报告"直接复用）
        "updated_at": time.time(),
    }


class SessionStore:
    # ------------------------------------------------------------ 读写
    def get(self, session_id: str | None, user_id: str = "demo") -> dict:
        if session_id:
            state = db.get_state(session_id)
            if state:
                return state
        s = new_session(user_id)
        db.upsert_session(s)
        return s

    def save(self, session: dict):
        session["updated_at"] = time.time()
        if not session.get("title") or session.get("title") in ("体检助手对话", "新对话", "未命名对话"):
            session["title"] = _auto_title(session)
        db.upsert_session(session)

    def reset(self, session_id: str | None, user_id: str = "demo",
              project: dict | None = None, batch: dict | None = None) -> dict:
        """新开对话：旧会话保留在历史里，不清空；只清掉没说过话的空会话。"""
        db.delete_empty_sessions(user_id)
        s = new_session(user_id, project, batch)
        db.upsert_session(s)
        return s

    # ------------------------------------------------------------ 历史
    def history(self, user_id: str = "demo", limit: int = 30) -> list[dict]:
        return db.list_sessions(user_id, limit)

    def messages(self, session_id: str) -> list[dict]:
        return db.list_messages(session_id)

    def delete(self, session_id: str):
        db.delete_session(session_id)

    def rename(self, session_id: str, title: str):
        db.rename_session(session_id, title)

    def latest_unfinished(self, user_id: str = "demo"):
        for row in self.history(user_id, 50):
            if row.get("step") in ("S1_PICK_SEGMENT", "S2_FILL", "S3_SUBMIT"):
                return self.get(row["id"], user_id)
        return None


def _auto_title(s: dict) -> str:
    seg = s.get("segment")
    if seg:
        return f"{seg['code']} 体检填报"
    intent = s.get("last_intent")
    mapped = {
        "REPORT": "评估报告",
        "SPEAK": "报告播报",
        "COMPARE": "批次比对",
        "TODO": "待办汇总",
        "LEDGER": "台账概览",
        "ASK": "标准问答",
        "START": "开始填报",
        "SUBMIT": "提交评分",
        "CAPABILITIES": "能力咨询",
    }.get(intent)
    if mapped:
        return mapped
    # 对话类会话：用用户第一句话当标题，别都叫"体检助手对话"
    first = (s.get("last_user_text") or "").strip()
    return first[:14] if first else "体检助手对话"


store = SessionStore()
