import sqlite3
import unittest
from unittest.mock import Mock, patch

from app import db, dialogue


class RecentMessageTests(unittest.TestCase):
    def test_recent_messages_returns_latest_rows_in_conversation_order(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("""
            CREATE TABLE messages (
                id INTEGER PRIMARY KEY, session_id TEXT, role TEXT, text TEXT,
                intent TEXT, payload_json TEXT, created_at TEXT
            )
        """)
        conn.executemany(
            "INSERT INTO messages VALUES (?, 'session', 'user', ?, NULL, NULL, '')",
            [(i, f"message-{i}") for i in range(1, 26)],
        )

        with patch("app.db.connect", return_value=conn):
            messages = db.list_recent_messages("session", 6)

        self.assertEqual([m["text"] for m in messages],
                         [f"message-{i}" for i in range(20, 26)])
        conn.close()

    def test_converse_does_not_repeat_the_current_user_message(self):
        history = [
            {"role": "user", "text": "之前的问题"},
            {"role": "agent", "text": "之前的回答"},
            {"role": "user", "text": "这个呢？"},
        ]
        with (
            patch("app.dialogue._context_pack", return_value="业务事实"),
            patch("app.dialogue.db.list_recent_messages", return_value=history) as recent,
            patch("app.dialogue.llm.converse", return_value="结合上下文的回答") as converse,
        ):
            result = dialogue._converse({"session_id": "session"}, "这个呢？", object())

        recent.assert_called_once_with("session", 7)
        self.assertEqual([m["text"] for m in converse.call_args.args[0]],
                         ["之前的问题", "之前的回答"])
        self.assertEqual(converse.call_args.args[1], "这个呢？")
        self.assertEqual(result["reply"], "结合上下文的回答")

    def test_fill_question_accepts_contextual_follow_up(self):
        self.assertTrue(dialogue._looks_like_question("那这个呢"))

    def test_context_pack_includes_active_fill_state(self):
        state = {
            "step": "S2_FILL",
            "segment": {"code": "MW-S007"},
            "cursor": 1,
            "items": [
                {"code": "A", "name": "管材", "dimName": "基础信息", "levels": [{"score": 4}]},
                {"code": "B", "name": "漏损率", "dimName": "运行状况",
                 "unit": "%", "levels": [{"score": 4}, {"score": 3}]},
            ],
            "values": {"A": {"value": "球墨铸铁"}},
        }
        java = Mock()
        java.get.return_value = {
            "kpi": {"segments": 1, "submitted": 0, "pending": 1, "avgScore": 0, "vetoCount": 0},
            "batches": [],
            "groups": [],
        }

        with (
            patch("app.dialogue.tools.context",
                  return_value=({"id": "project", "name": "项目"}, {"id": "batch"})),
            patch("app.dialogue._std_for_chat", return_value=None),
        ):
            context = dialogue._context_pack(state, java, "那这个呢")

        self.assertIn("当前细项：运行状况/漏损率（单位：%）", context)
        self.assertIn("管材=球墨铸铁", context)

    def test_context_pack_uses_the_selected_batch_not_the_first_batch(self):
        state = {
            "step": "IDLE",
            "project": {"id": 1, "name": "项目"},
            "batch": {"id": 2, "batchNo": "B-2"},
        }
        java = Mock()
        java.get.return_value = {
            "kpi": {"segments": 0, "submitted": 0, "pending": 0, "avgScore": 0, "vetoCount": 0},
            "batches": [
                {"id": 1, "batchNo": "B-1", "stdVersionNo": "V1"},
                {"id": 2, "batchNo": "B-2", "stdVersionNo": "V2"},
            ],
            "groups": [],
        }

        with (
            patch("app.dialogue.tools.context",
                  return_value=({"id": 1, "name": "项目"}, {"id": 2, "batchNo": "B-2"})),
            patch("app.dialogue._std_for_chat", return_value=None),
        ):
            context = dialogue._context_pack(state, java, "这个怎么样？")

        self.assertIn("批次：B-2", context)
        self.assertIn("标准版本：V2", context)
        self.assertNotIn("批次：B-1", context)


if __name__ == "__main__":
    unittest.main()
