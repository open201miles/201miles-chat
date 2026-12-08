"""
Tests für Session-Verwaltung und Store-Integration.

Szenarien:
  1. Verlauf wird korrekt im Store persistiert.
  2. clear_session löscht Store-Eintrag und In-memory-State.
  3. Kontext-Komprimierung verkürzt langen Verlauf.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from miles201_chat.backend import ModelBackend
from miles201_chat.runtime import ChatRuntime
from miles201_chat.store import SQLiteChatStore


def run(coro):
    return asyncio.run(coro)


class FixedBackend(ModelBackend):
    def __init__(self, reply="OK"):
        self._reply = reply

    async def chat(self, messages, tools=None, think=True, model=None):
        return {"content": self._reply, "tool_calls": None, "raw_message": {}}

    def list_models(self):
        return ["fixed"]

    def get_default_model(self):
        return "fixed"


# ---------------------------------------------------------------------------
# Test 1: Persistenz im SQLiteChatStore
# ---------------------------------------------------------------------------


def test_session_persistence():
    store = SQLiteChatStore(":memory:")
    backend = FixedBackend("Antwort")
    runtime = ChatRuntime(backend, store=store)

    run(runtime.process("Erste Nachricht", chat_id="u1"))
    run(runtime.process("Zweite Nachricht", chat_id="u1"))

    loaded = store.load("u1")
    roles = [m["role"] for m in loaded]
    assert roles == ["user", "assistant", "user", "assistant"]
    assert loaded[0]["content"] == "Erste Nachricht"
    assert loaded[1]["content"] == "Antwort"


# ---------------------------------------------------------------------------
# Test 2: clear_session
# ---------------------------------------------------------------------------


def test_clear_session():
    store = SQLiteChatStore(":memory:")
    backend = FixedBackend("OK")
    runtime = ChatRuntime(backend, store=store)

    run(runtime.process("Hallo", chat_id="u2"))
    assert len(store.load("u2")) > 0

    runtime.clear_session("u2")
    assert store.load("u2") == []
    assert "u2" not in runtime._sessions


# ---------------------------------------------------------------------------
# Test 3: Separate Sessions bleiben getrennt
# ---------------------------------------------------------------------------


def test_separate_sessions():
    store = SQLiteChatStore(":memory:")
    backend = FixedBackend("OK")
    runtime = ChatRuntime(backend, store=store)

    run(runtime.process("A-Session", chat_id="ua"))
    run(runtime.process("B-Session", chat_id="ub"))

    a_msgs = store.load("ua")
    b_msgs = store.load("ub")

    assert any(m["content"] == "A-Session" for m in a_msgs)
    assert any(m["content"] == "B-Session" for m in b_msgs)
    assert not any(m["content"] == "B-Session" for m in a_msgs)


def test_in_memory_store_serializes_concurrent_writes():
    store = SQLiteChatStore(":memory:")

    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [
            pool.submit(store.append, "concurrent", "user", str(index)) for index in range(200)
        ]
        for future in futures:
            future.result()

    assert len(store.load("concurrent")) == 200
