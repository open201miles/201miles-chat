"""Tests for the task store and the planning mode.

The planning run uses a mock backend that emits real tool calls, so the test
exercises the whole path -- prompt, tool registration, store writes -- rather
than asserting that a string was formatted.
"""

from __future__ import annotations

import asyncio

import pytest

from miles201_chat.backend import ModelBackend
from miles201_chat.plan import PLAN_PROMPT, plan, register_task_tools
from miles201_chat.runtime import ChatRuntime
from miles201_chat.taskstore import PRIORITIES, SQLiteTaskStore, Task, TaskStore
from miles201_chat.tools import ToolRegistry


def run(coro):
    return asyncio.run(coro)


@pytest.fixture()
def store():
    s = SQLiteTaskStore()
    yield s
    s.close()


# --- store ------------------------------------------------------------------


def test_store_erfuellt_protokoll(store):
    assert isinstance(store, TaskStore)


def test_anlegen_und_auflisten(store):
    tid = store.add("Etwas bauen", description="lies nur core.py", category="p")
    tasks = store.list(category="p")
    assert [t.id for t in tasks] == [tid]
    assert tasks[0].description == "lies nur core.py"


def test_titel_ist_pflicht(store):
    with pytest.raises(ValueError):
        store.add("   ")


def test_unbekannte_prioritaet_faellt_auf_default(store):
    tid = store.add("x", priority="dringend")
    assert store.list()[0].priority == "P3"
    assert tid


def test_reihenfolge_nach_prioritaet_nicht_nach_id(store):
    spaet = store.add("wichtig", priority="P1")
    frueh_id = store.add("unwichtig", priority="P4")
    assert [t.id for t in store.list()] == [spaet, frueh_id]


def test_done_meldet_unbekannte_id(store):
    assert store.done(999) is False
    tid = store.add("x")
    assert store.done(tid) is True
    assert store.list() == []


def test_abhaengigkeit_blockiert_bis_erledigt(store):
    a = store.add("zuerst", category="p")
    b = store.add("danach", category="p", depends_on=str(a))
    assert [t.id for t in store.ready(category="p")] == [a]
    store.done(a)
    assert [t.id for t in store.ready(category="p")] == [b]


def test_kaputte_abhaengigkeit_blockiert_nicht():
    """Ein unlesbarer Eintrag darf nicht auf einen Task warten lassen,
    den es nicht geben kann."""
    assert Task(1, "x", depends_on="abc, 3, ").dependency_ids() == {3}
    assert Task(1, "x", depends_on="").dependency_ids() == set()


def test_prioritaeten_sind_geordnet():
    assert PRIORITIES[0] == "P1" and PRIORITIES[-1] == "P4"


# --- planning ---------------------------------------------------------------


class PlanningBackend(ModelBackend):
    """Legt zwei Pakete an, dann meldet es FERTIG."""

    def __init__(self, calls):
        self._calls = list(calls)
        self.seen_prompt = ""

    async def chat(self, messages, tools=None, think=True, model=None):
        if not self.seen_prompt and messages:
            self.seen_prompt = messages[-1].get("content", "")
        if self._calls:
            args = self._calls.pop(0)
            return {
                "content": "",
                "tool_calls": [{"function": {"name": "task_add", "arguments": args}}],
                "raw_message": {"role": "assistant", "content": ""},
            }
        return {"content": "FERTIG - nach Ansichten geschnitten.", "tool_calls": None, "raw_message": {}}

    def list_models(self):
        return ["mock"]

    def get_default_model(self):
        return "mock"


def _runtime(backend, store):
    registry = ToolRegistry()
    register_task_tools(registry, store)
    return ChatRuntime(backend, registry=registry)


def test_plan_legt_pakete_an(store):
    backend = PlanningBackend([
        {"title": "Grundgeruest steht", "description": "lies core.py 1-60",
         "category": "demo", "priority": "P1"},
        {"title": "Liste zeigt Noten", "description": "nutzt Profile.load",
         "category": "demo", "priority": "P2", "depends_on": "1"},
    ])
    result = run(plan(_runtime(backend, store), "Baue die Oberflaeche", store,
                      category="demo", context_tokens=32768))

    assert [t.title for t in result.tasks] == ["Grundgeruest steht", "Liste zeigt Noten"]
    assert result.ok
    assert "FERTIG" in result.answer


def test_plan_meldet_pakete_ohne_lesevorgabe(store):
    """Ein Paket ohne Beschreibung wird angelegt, aber gemeldet - sonst
    liest das Modell spaeter wieder alles."""
    backend = PlanningBackend([
        {"title": "Irgendwas bauen", "category": "demo"},
    ])
    result = run(plan(_runtime(backend, store), "Auftrag", store, category="demo"))

    assert len(result.tasks) == 1
    assert result.without_description == result.tasks
    assert not result.ok


def test_plan_zaehlt_nur_wirklich_angelegte(store):
    """Was zaehlt, ist der Store-Inhalt - nicht was das Modell behauptet."""
    store.add("schon vorher da", category="demo")
    backend = PlanningBackend([{"title": "neu", "description": "d", "category": "demo"}])
    result = run(plan(_runtime(backend, store), "Auftrag", store, category="demo"))
    assert [t.title for t in result.tasks] == ["neu"]


def test_plan_trennt_nach_kategorie(store):
    backend = PlanningBackend([{"title": "a", "description": "d", "category": "andere"}])
    result = run(plan(_runtime(backend, store), "Auftrag", store, category="demo"))
    assert result.tasks == [], "ein Paket mit fremder category gehoert nicht zum Plan"


def test_prompt_nennt_fenstergroesse_und_kategorie(store):
    backend = PlanningBackend([])
    run(plan(_runtime(backend, store), "Mein Auftrag", store,
             category="demo", context_tokens=8192, min_tasks=2, max_tasks=4))
    assert "8192" in backend.seen_prompt
    assert "demo" in backend.seen_prompt
    assert "Mein Auftrag" in backend.seen_prompt
    assert "2 bis 4 Pakete" in backend.seen_prompt


def test_leerer_auftrag_wird_abgelehnt(store):
    with pytest.raises(ValueError):
        run(plan(_runtime(PlanningBackend([]), store), "   ", store, category="demo"))


def test_store_fehler_wird_nicht_als_erfolg_gemeldet(store):
    """Ein fehlgeschlagener Store-Schreibvorgang darf nicht wie ein
    angelegtes Paket aussehen."""
    registry = ToolRegistry()

    class KaputterStore(SQLiteTaskStore):
        def add(self, *a, **k):
            raise RuntimeError("Platte voll")

    kaputt = KaputterStore()
    register_task_tools(registry, kaputt)
    antwort = registry.execute("task_add", {"title": "x"}, "safe")
    assert "nicht angelegt" in str(antwort)
    kaputt.close()


def test_prompt_verlangt_lesevorgabe():
    """Ohne diese Regel ist die ganze Zerlegung umsonst."""
    # Auf Begriffe pruefen, nicht auf Fliesstext: der Prompt ist umgebrochen,
    # ein Satz steht dort selten in einer Zeile.
    assert "Lesevorgabe" in PLAN_PROMPT
    assert "core.py Zeilen 1-60" in PLAN_PROMPT, "Beispiel macht die Regel greifbar"
