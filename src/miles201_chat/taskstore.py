"""Task storage: what the planning mode needs from whatever holds the tasks.

``ChatRuntime`` stays out of this deliberately.  A task store is a host
concern -- one system keeps its tasks in ``taskplan``, another in its own
database, a third has none at all -- and binding the library to one of them
would cost exactly the neutrality that makes ``ToolProvider`` useful.

``SQLiteTaskStore`` below is the batteries-included implementation: it owns
its own table and asks nothing of the host.  A host that already has tasks
writes an adapter satisfying :class:`TaskStore` instead.
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol, runtime_checkable

#: Priorities, best first.  Deliberately a fixed set: free-text priorities
#: cannot be ordered, and an ordering is the whole point of having them.
PRIORITIES = ("P1", "P2", "P3", "P4")

OPEN_STATES = ("open", "in_progress", "blocked")


@dataclass(frozen=True)
class Task:
    """One work package.

    ``description`` carries what to do *and* what to read for it.  That
    second half is not decoration: a package that does not state its own
    scope forces the model to read the whole project before it can start,
    which is the failure the planning mode exists to prevent.
    """

    id: int
    title: str
    description: str = ""
    category: str = ""
    priority: str = "P3"
    status: str = "open"
    depends_on: str = ""

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_STATES

    def dependency_ids(self) -> set[int]:
        """Task ids this one waits for; unparseable entries are ignored.

        A malformed dependency must not block work -- silently waiting for a
        task that cannot exist is worse than starting too early.
        """
        out: set[int] = set()
        for part in (self.depends_on or "").replace(";", ",").split(","):
            part = part.strip()
            if part.isdigit():
                out.add(int(part))
        return out


@runtime_checkable
class TaskStore(Protocol):
    """What the planning mode requires from a task backend."""

    def add(
        self,
        title: str,
        *,
        description: str = "",
        category: str = "",
        priority: str = "P3",
        depends_on: str = "",
    ) -> int:
        """Create a task, return its id."""
        ...

    def list(
        self,
        *,
        category: str | None = None,
        only_open: bool = True,
        limit: int = 100,
    ) -> list[Task]:
        """Tasks, best priority first."""
        ...

    def done(self, task_id: int) -> bool:
        """Mark one task complete; ``False`` if it did not exist."""
        ...


class SQLiteTaskStore:
    """Batteries-included store; owns its own table.

    Separate from :class:`SQLiteChatStore` on purpose even when both point at
    one file: chat history is disposable, a task list is not, and a host
    should be able to wipe one without touching the other.
    """

    TABLE = "miles201_tasks"

    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        # One connection guarded by a lock: the runtime runs tool calls in a
        # thread, so the connection cannot assume a single thread.
        self._lock = threading.Lock()
        self._con = sqlite3.connect(self.path, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._ensure_table()

    def _ensure_table(self) -> None:
        with self._lock:
            self._con.execute(
                f"""CREATE TABLE IF NOT EXISTS {self.TABLE} (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    category TEXT DEFAULT '',
                    priority TEXT DEFAULT 'P3',
                    status TEXT DEFAULT 'open',
                    depends_on TEXT DEFAULT '',
                    created_at TEXT,
                    updated_at TEXT
                )"""
            )
            self._con.execute(
                f"CREATE INDEX IF NOT EXISTS idx_{self.TABLE}_cat "
                f"ON {self.TABLE}(category, status)"
            )
            self._con.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            title=row["title"],
            description=row["description"] or "",
            category=row["category"] or "",
            priority=row["priority"] or "P3",
            status=row["status"] or "open",
            depends_on=row["depends_on"] or "",
        )

    def add(
        self,
        title: str,
        *,
        description: str = "",
        category: str = "",
        priority: str = "P3",
        depends_on: str = "",
    ) -> int:
        title = (title or "").strip()
        if not title:
            raise ValueError("Task ohne Titel")
        if priority not in PRIORITIES:
            priority = "P3"
        now = self._now()
        with self._lock:
            cur = self._con.execute(
                f"INSERT INTO {self.TABLE} "
                "(title, description, category, priority, status, depends_on, "
                " created_at, updated_at) VALUES (?, ?, ?, ?, 'open', ?, ?, ?)",
                (title, description or "", category or "", priority,
                 depends_on or "", now, now),
            )
            self._con.commit()
            neu_id = cur.lastrowid
            if neu_id is None:          # sqlite3 laesst das offen; ohne id ist
                raise RuntimeError("INSERT lieferte keine Task-ID")
            return int(neu_id)

    def list(
        self,
        *,
        category: str | None = None,
        only_open: bool = True,
        limit: int = 100,
    ) -> list[Task]:
        sql = f"SELECT * FROM {self.TABLE}"
        where, params = [], []
        if category is not None:
            where.append("category = ?")
            params.append(category)
        if only_open:
            where.append("status IN (%s)" % ",".join("?" * len(OPEN_STATES)))
            params.extend(OPEN_STATES)
        if where:
            sql += " WHERE " + " AND ".join(where)
        # Priority is text, so order by its position in PRIORITIES rather than
        # alphabetically -- which would happen to work for P1..P4 but breaks
        # the moment a host uses different labels.
        sql += " ORDER BY CASE priority"
        for i, p in enumerate(PRIORITIES):
            sql += f" WHEN '{p}' THEN {i}"
        sql += f" ELSE {len(PRIORITIES)} END, id LIMIT ?"
        params.append(max(1, int(limit)))
        with self._lock:
            rows = self._con.execute(sql, params).fetchall()
        return [self._row_to_task(r) for r in rows]

    def done(self, task_id: int) -> bool:
        with self._lock:
            cur = self._con.execute(
                f"UPDATE {self.TABLE} SET status='done', updated_at=? WHERE id=?",
                (self._now(), int(task_id)),
            )
            self._con.commit()
            return cur.rowcount > 0

    def ready(self, *, category: str | None = None) -> list[Task]:
        """Open tasks whose dependencies are all done.

        Not part of the protocol: a host with its own scheduler decides
        readiness itself.  Offered here because a plain store otherwise
        hands out work that cannot be started yet.
        """
        # Read one consistent snapshot without a history cap. The category
        # selects candidates only; prerequisite IDs belong to the whole store.
        with self._lock:
            rows = self._con.execute(f"SELECT * FROM {self.TABLE} ORDER BY priority, id").fetchall()
        alle = [self._row_to_task(row) for row in rows]
        erledigt = {t.id for t in alle if t.status == "done"}
        return [t for t in alle if t.is_open and (category is None or t.category == category)
                and t.dependency_ids() <= erledigt]

    def get_tasks(self, task_ids: set[int]) -> list[Task]:
        """Optional ID readback optimization; not required by ``TaskStore``."""
        ids = sorted(task_ids)
        rows = []
        with self._lock:
            for start in range(0, len(ids), 900):
                batch = ids[start:start + 900]
                placeholders = ",".join("?" for _ in batch)
                rows.extend(self._con.execute(
                    f"SELECT * FROM {self.TABLE} WHERE id IN ({placeholders})", batch,
                ).fetchall())
        return sorted((self._row_to_task(row) for row in rows),
                      key=lambda t: (PRIORITIES.index(t.priority)
                                     if t.priority in PRIORITIES else len(PRIORITIES), t.id))

    def close(self) -> None:
        with self._lock:
            self._con.close()
