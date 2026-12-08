"""Planning mode: the model cuts a brief into work packages itself.

A large brief makes the whole project prerequisite reading.  Measured on a
32k-token window: an "build the interface" brief produced 25 tool rounds of
reading and no file; the same work as three packages, each naming what to
read, produced a running interface.

So the cut matters more than the wording, and only the model knows how much
prior knowledge a step really needs.  This module hands it the task tools and
the rules for a good cut -- it does not cut anything itself.

    store = SQLiteTaskStore("tasks.db")
    register_task_tools(runtime.registry, store)
    tasks = await plan(runtime, brief, store, category="myproject")

Afterwards a runner walks the packages, each in a fresh session.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps

from .runtime import ChatRuntime, RunResult
from .taskstore import Task, TaskStore
from .tools import tool_def

PLAN_PROMPT = """Du planst, du baust noch nicht.

Zerlege den folgenden Auftrag in Arbeitspakete und lege jedes per
task_add an. Baue in diesem Durchgang NICHTS.

REGELN FUER DEN SCHNITT:
- {min_tasks} bis {max_tasks} Pakete. Weniger heisst zu grob, mehr zerfasert.
- Jedes Paket muss in einem Zug erledigt werden koennen, ohne dass dafuer das
  ganze Projekt gelesen werden muss. Das ist der Zweck: Dein Kontextfenster
  fasst {context} Token - ein Paket, das mehr Vorwissen verlangt, ist zu gross.
- Jedes Paket beginnt mit dem Ergebnis, nicht mit der Taetigkeit:
  "Faecherliste zeigt Noten an", nicht "an der Faecherliste arbeiten".
- In die description gehoert BEIDES: was zu tun ist UND was dafuer zu lesen
  ist ("lies nur core.py Zeilen 1-60"). Ohne Lesevorgabe liest das Modell
  spaeter wieder alles - dann war die Zerlegung umsonst.
- Wo moeglich einen Pruefbefehl nennen, an dem das Paket erkennbar fertig ist.
- depends_on nur setzen, wo ein Paket ein anderes wirklich voraussetzt. Eine
  erfundene Abhaengigkeit blockiert Arbeit, die parallel laufen koennte.
- Reihenfolge ueber priority: P1 zuerst, dann P2, P3, P4.
- category IMMER "{category}", sonst findet der Runner die Pakete nicht.

Nenne am Ende in einem Satz, warum du so geschnitten hast. Dann FERTIG.

--- AUFTRAG ---
{brief}
"""


@dataclass
class _Capture:
    store: TaskStore
    ids: set[int] = field(default_factory=set)
    issues: list[str] = field(default_factory=list)


_capture: ContextVar[_Capture | None] = ContextVar("miles201_plan_capture", default=None)


def record_task_created(store: TaskStore, task_id: int) -> None:
    """Host task tools call this after a successful add, in the caller's context.

    ``register_task_tools`` does this automatically. ``asyncio.to_thread``
    propagates the context. Unrelated stores and calls outside a plan are ignored.
    Only IDs are recorded; returned values are read back from the store.
    """
    capture = _capture.get()
    if capture is not None and capture.store is store:
        capture.ids.add(task_id)


def _read_created(store: TaskStore, ids: set[int]) -> list[Task]:
    if not ids:
        return []
    lookup = getattr(store, "get_tasks", None)
    if callable(lookup):
        return [t for t in lookup(ids) if t.id in ids]
    # Legacy adapters need only add/list/done. Expand until all captured IDs
    # are read or the adapter returns no more rows; never infer from arguments
    # and never substitute a larger fixed top-N snapshot.
    limit = 100
    previous: set[int] = set()
    found: dict[int, Task] = {}
    while True:
        rows = store.list(only_open=False, limit=limit)
        seen = {t.id for t in rows}
        found.update((t.id, t) for t in rows if t.id in ids)
        if ids <= found.keys() or len(rows) < limit or seen == previous:
            return list(found.values())
        previous = seen
        limit *= 2


@dataclass(frozen=True)
class PlanResult:
    """What a planning run produced, and what is wrong with it."""

    tasks: list[Task]
    answer: str
    run: RunResult = field(default_factory=lambda: RunResult(""))
    issues: tuple[str, ...] = ()

    @property
    def without_description(self) -> list[Task]:
        """Packages that never said what to read.

        Reported rather than rejected: a thin package is still a package, and
        silently dropping the model's work would hide the miss instead of
        surfacing it.
        """
        return [t for t in self.tasks if not t.description.strip()]

    @property
    def packages_ok(self) -> bool:
        """Package-quality predicate, independent of runtime completion."""
        return bool(self.tasks) and not self.without_description

    @property
    def ok(self) -> bool:
        return self.run.ok and self.packages_ok and not self.issues


def register_task_tools(registry, store: TaskStore) -> None:
    """Give the model ``task_add``, ``task_list`` and ``task_done``.

    Registered against the caller's registry rather than built into the
    runtime: a host that already exposes its own task tools should not end
    up with two of them.
    """

    def observed(handler):
        @wraps(handler)
        def call(*args, **kwargs):
            try:
                return handler(*args, **kwargs)
            except Exception:
                capture = _capture.get()
                if capture is not None and capture.store is store:
                    capture.issues.append("task_tool_error")
                raise
        return call

    @observed
    def _add(name, args, mode, policy):
        titel = (args.get("title") or "").strip()
        if not titel:
            raise ValueError("Kein Titel angegeben.")
        try:
            tid = store.add(
                titel,
                description=args.get("description", ""),
                category=args.get("category", ""),
                priority=args.get("priority", "P3"),
                depends_on=args.get("depends_on", ""),
            )
        except Exception as e:                       # Store-Fehler nicht
            capture = _capture.get()
            if capture is not None and capture.store is store:
                capture.issues.append("task_store_error")
            return f"Task nicht angelegt: {e}"       # als Erfolg ausgeben
        record_task_created(store, tid)
        hinweis = "" if args.get("description") else "  (ohne Beschreibung - was ist zu lesen?)"
        return f"Task #{tid} angelegt: {titel}{hinweis}"

    @observed
    def _list(name, args, mode, policy):
        tasks = store.list(category=args.get("category") or None, limit=50)
        if not tasks:
            return "Keine offenen Tasks."
        return "\n".join(
            f"#{t.id} [{t.priority}] {t.title}"
            + (f" (nach {t.depends_on})" if t.depends_on else "")
            for t in tasks
        )

    @observed
    def _done(name, args, mode, policy):
        tid = args.get("task_id")
        if tid is None:
            return "Keine Task-ID angegeben."
        return f"Task #{tid} erledigt." if store.done(int(tid)) else f"Task #{tid} nicht gefunden."

    registry.register(
        definition=tool_def(
            "task_add",
            "Ein Arbeitspaket anlegen",
            {
                "title": {"type": "string", "description": "Ergebnis des Pakets, nicht die Taetigkeit"},
                "description": {"type": "string", "description": "Was zu tun ist UND was dafuer zu lesen ist"},
                "category": {"type": "string", "description": "Projekt-/Themenzuordnung"},
                "priority": {"type": "string", "description": "P1 (zuerst) bis P4"},
                "depends_on": {"type": "string", "description": "IDs vorausgesetzter Pakete, kommagetrennt"},
            },
            ["title"],
        ),
        handler=_add,
    )
    registry.register(
        definition=tool_def(
            "task_list",
            "Offene Arbeitspakete auflisten",
            {"category": {"type": "string", "description": "Nur diese Zuordnung"}},
        ),
        handler=_list,
    )
    registry.register(
        definition=tool_def(
            "task_done",
            "Ein Arbeitspaket abhaken",
            {"task_id": {"type": "integer", "description": "ID des Pakets"}},
            ["task_id"],
        ),
        handler=_done,
    )


async def plan(
    runtime,
    brief: str,
    store: TaskStore,
    *,
    category: str,
    chat_id: str = "",
    min_tasks: int = 3,
    max_tasks: int = 8,
    context_tokens: int = 32_768,
) -> PlanResult:
    """Let the model cut ``brief`` into tasks and return what it created.

    Successful task-add IDs are captured per invocation, then read back from
    the store. Hosts with their own tools must call ``record_task_created``.
    No global before/after snapshot can attribute parallel writers correctly.
    """
    if not brief.strip():
        raise ValueError("Leerer Auftrag")

    prompt = PLAN_PROMPT.format(
        min_tasks=min_tasks,
        max_tasks=max_tasks,
        context=context_tokens,
        category=category,
        brief=brief.strip(),
    )
    capture = _Capture(store)
    token = _capture.set(capture)
    try:
        process_result = getattr(runtime, "process_result", None)
        # A host's existing process() override is authoritative. An inherited
        # structured method must not silently bypass that customization.
        legacy_override = (
            isinstance(runtime, ChatRuntime)
            and getattr(runtime.process, "__func__", None) is not ChatRuntime.process
            and getattr(process_result, "__func__", None) is ChatRuntime.process_result
        )
        if callable(process_result) and not legacy_override:
            outcome = await process_result(prompt, chat_id or f"plan-{category}")
        else:
            # Legacy runtimes still work, but a string alone proves no status.
            outcome = RunResult(await runtime.process(prompt, chat_id or f"plan-{category}") or "")
        try:
            created = _read_created(store, capture.ids)
        except Exception:
            created = []
            capture.issues.append("task_readback_error")
        if capture.ids - {t.id for t in created}:
            capture.issues.append("task_readback_missing")
        if not capture.ids:
            capture.issues.append("no_creation_receipts: use register_task_tools or record_task_created")
        tasks = [t for t in created if t.category == category]
        return PlanResult(tasks, outcome.answer, outcome, tuple(capture.issues))
    finally:
        _capture.reset(token)
