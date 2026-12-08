"""
Injizierbarer Session-Store für 201miles-chat.

Provenance: Design extrahiert aus BACH hub/_services/chat/chat_runtime.py;
  BACH hardcodet bach.db — hier ersetzt durch Protocol + SQLite-Default.

Der Store hält Chat-Verläufe persistent. Wer keinen Store übergibt, bekommt
den in-memory-Fallback (SQLiteChatStore mit ':memory:').
"""

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol


class ChatStore(Protocol):
    """Minimales Store-Interface für Chat-Verläufe."""

    def load(self, chat_id: str) -> list[dict]:
        """Gesamten Verlauf für eine chat_id laden."""
        ...

    def append(self, chat_id: str, role: str, content: str) -> None:
        """Einzelne Nachricht anhängen."""
        ...

    def clear(self, chat_id: str) -> None:
        """Verlauf einer chat_id löschen."""
        ...

    def replace(self, chat_id: str, messages: list[dict]) -> None:
        """Verlauf komplett ersetzen (z. B. nach Komprimierung)."""
        ...


class SQLiteChatStore:
    """SQLite-Implementierung des ChatStore-Protocols.

    Standard-Pfad: ``~/.201miles/chat.db`` (außer bei ':memory:').
    """

    _SCHEMA = """
    CREATE TABLE IF NOT EXISTS chat_messages (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        chat_id   TEXT    NOT NULL,
        role      TEXT    NOT NULL,
        content   TEXT    NOT NULL,
        ts        TEXT    NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX IF NOT EXISTS idx_chat_messages_chat_id
        ON chat_messages (chat_id);
    """

    def __init__(self, db_path: str = ""):
        if not db_path:
            db_dir = Path.home() / ".201miles"
            db_dir.mkdir(parents=True, exist_ok=True)
            db_path = str(db_dir / "chat.db")
        self.db_path = db_path
        self._lock = threading.RLock()
        self._init()

    def _init(self):
        # `:memory:` muss dieselbe Verbindung behalten — einmalig öffnen
        if self.db_path == ":memory:":
            self._conn = sqlite3.connect(":memory:", check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA busy_timeout = 30000")
            self._conn.executescript(self._SCHEMA)
        else:
            self._conn = None
            with self._connect() as conn:
                conn.execute("PRAGMA journal_mode = WAL")
                conn.executescript(self._SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        if self._conn is not None:
            return self._conn
        conn = sqlite3.connect(self.db_path, timeout=30, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        return conn

    @contextmanager
    def _connection(self):
        """Yield a connection and close disk-backed handles deterministically."""
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            if self._conn is None:
                conn.close()

    def load(self, chat_id: str) -> list[dict]:
        with self._lock:
            with self._connection() as conn:
                rows = conn.execute(
                    "SELECT role, content FROM chat_messages WHERE chat_id = ? ORDER BY id",
                    (chat_id,),
                ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in rows]

    def append(self, chat_id: str, role: str, content: str) -> None:
        with self._lock:
            with self._connection() as conn:
                conn.execute(
                    "INSERT INTO chat_messages (chat_id, role, content) VALUES (?, ?, ?)",
                    (str(chat_id), str(role), str(content)),
                )

    def clear(self, chat_id: str) -> None:
        with self._lock:
            with self._connection() as conn:
                conn.execute("DELETE FROM chat_messages WHERE chat_id = ?", (chat_id,))

    def replace(self, chat_id: str, messages: list[dict]) -> None:
        with self._lock:
            with self._connection() as conn:
                conn.execute("DELETE FROM chat_messages WHERE chat_id = ?", (chat_id,))
                conn.executemany(
                    "INSERT INTO chat_messages (chat_id, role, content) VALUES (?, ?, ?)",
                    [(str(chat_id), str(m["role"]), str(m.get("content", ""))) for m in messages],
                )

    def close(self) -> None:
        """Close the retained in-memory connection, if any."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
