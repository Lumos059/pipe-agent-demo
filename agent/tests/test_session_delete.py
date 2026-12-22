import sqlite3
import unittest
from unittest.mock import patch

from app import db, session


class SessionDeleteTests(unittest.TestCase):
    def test_delete_removes_session_and_its_messages(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE sessions (id TEXT PRIMARY KEY);
            CREATE TABLE messages (id INTEGER PRIMARY KEY, session_id TEXT);
            INSERT INTO sessions VALUES ('session-to-delete');
            INSERT INTO messages VALUES (1, 'session-to-delete');
            INSERT INTO messages VALUES (2, 'session-to-keep');
        """)
        self.addCleanup(conn.close)

        with patch("app.db.connect", return_value=conn):
            session.store.delete("session-to-delete")

        self.assertIsNone(
            conn.execute("SELECT id FROM sessions WHERE id = 'session-to-delete'").fetchone()
        )
        self.assertIsNone(
            conn.execute("SELECT id FROM messages WHERE session_id = 'session-to-delete'").fetchone()
        )
        self.assertIsNotNone(
            conn.execute("SELECT id FROM messages WHERE session_id = 'session-to-keep'").fetchone()
        )


if __name__ == "__main__":
    unittest.main()
