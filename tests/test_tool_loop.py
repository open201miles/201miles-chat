"""
Tests für den JSON-Tool-Use-Loop mit gemocktem Backend.

Szenarien:
  1. Kein Tool-Call → direkte Antwort.
  2. Ein Tool-Call → Ausführung → zweite Backend-Antwort.
  3. Maximale Tool-Runden werden respektiert.
  4. Loop-Mode (auto_continue) schiebt nach, statt zurückzufragen.
  5. Ziel-Gegenprüfung (goal) läuft genau einmal.
"""

import asyncio
from copy import deepcopy

import pytest

from miles201_chat.backend import ModelBackend
from miles201_chat.runtime import ChatRuntime, RunStatus
from miles201_chat.tools import ToolRegistry, tool_def


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------


def run(coro):
    return asyncio.run(coro)


class MockBackend(ModelBackend):
    """Testzweck-Backend: gibt vorprogrammierte Antworten zurück."""

    def __init__(self, responses):
        self._responses = list(responses)
        self._call_count = 0

    async def chat(self, messages, tools=None, think=True, model=None):
        r = self._responses[self._call_count % len(self._responses)]
        self._call_count += 1
        return r

    def list_models(self):
        return ["mock-model"]

    def get_default_model(self):
        return "mock-model"


# ---------------------------------------------------------------------------
# Test 1: direkte Antwort ohne Tool-Call
# ---------------------------------------------------------------------------


def test_no_tool_call():
    backend = MockBackend(
        [
            {"content": "Hallo Welt!", "tool_calls": None, "raw_message": {}},
        ]
    )
    runtime = ChatRuntime(backend)
    answer = run(runtime.process("Hallo", chat_id="t1"))
    assert answer == "Hallo Welt!"


# ---------------------------------------------------------------------------
# Test 2: Tool-Call → Ausführung → Abschluss
# ---------------------------------------------------------------------------


def test_single_tool_call():
    """Backend ruft 'echo_tool' auf, Runtime führt es aus, Backend gibt Antwort."""
    call_log = []

    def echo_handler(name, args, mode, policy):
        call_log.append((name, args))
        return f"Echo: {args.get('msg', '')}"

    registry = ToolRegistry()
    registry.register(
        definition=tool_def(
            "echo_tool",
            "Gibt Text zurück",
            {
                "msg": {"type": "string", "description": "Text"},
            },
            ["msg"],
        ),
        handler=echo_handler,
    )

    # Runde 1: Backend gibt Tool-Call zurück
    # Runde 2: Backend gibt finale Antwort zurück
    backend = MockBackend(
        [
            {
                "content": "",
                "tool_calls": [{"function": {"name": "echo_tool", "arguments": {"msg": "Test"}}}],
                "raw_message": {"role": "assistant", "content": ""},
            },
            {"content": "Fertig.", "tool_calls": None, "raw_message": {}},
        ]
    )

    runtime = ChatRuntime(backend, registry=registry)
    answer = run(runtime.process("Bitte Echo ausführen", chat_id="t2"))

    assert len(call_log) == 1
    assert call_log[0] == ("echo_tool", {"msg": "Test"})
    assert answer == "Fertig."


# ---------------------------------------------------------------------------
# Test 3: maximale Tool-Runden
# ---------------------------------------------------------------------------


def test_max_tool_rounds():
    """Nach max_tool_rounds stoppt die Runtime und gibt den letzten Content zurück."""
    backend = MockBackend(
        [
            {
                "content": "Zwischenantwort",
                "tool_calls": [
                    {"function": {"name": "safe_shell", "arguments": {"command": "whoami"}}}
                ],
                "raw_message": {"role": "assistant"},
            }
        ]
    )
    # max_tool_rounds=2 → nach 3 Backend-Aufrufen stoppt die Schleife
    runtime = ChatRuntime(backend, max_tool_rounds=2)
    answer = run(runtime.process("Loop-Test", chat_id="t3"))
    assert "Zwischenantwort" in answer or "Max Tool-Runden" in answer


# ---------------------------------------------------------------------------
# Test 4-8: Loop-Mode (auto_continue) und Ziel-Gegenprüfung (goal)
# ---------------------------------------------------------------------------


class RecordingBackend(MockBackend):
    """Wie MockBackend, merkt sich aber die gesendeten Nachrichten."""

    def __init__(self, responses):
        super().__init__(responses)
        self.sent = []

    async def chat(self, messages, tools=None, think=True, model=None):
        self.sent.append(list(messages))
        return await super().chat(messages, tools=tools, think=think, model=model)


def _antwort(text):
    return {"content": text, "tool_calls": None, "raw_message": {}}


def test_loop_mode_ist_standardmaessig_aus():
    """Ohne auto_continue endet der Loop bei der ersten Antwort - wie bisher."""
    backend = RecordingBackend([_antwort("Soll ich weitermachen?")])
    runtime = ChatRuntime(backend)
    assert runtime.auto_continue == 0
    answer = run(runtime.process("Bau etwas", chat_id="auto-aus"))
    assert answer == "Soll ich weitermachen?"
    assert len(backend.sent) == 1, "ohne Loop-Mode darf nicht nachgeschoben werden"


def test_loop_mode_schiebt_nach_statt_zurueckzufragen():
    backend = RecordingBackend([_antwort("Soll ich weitermachen?"), _antwort("FERTIG")])
    runtime = ChatRuntime(backend, auto_continue=3)
    answer = run(runtime.process("Bau etwas", chat_id="auto-an"))
    assert answer == "FERTIG"
    assert len(backend.sent) == 2, "es muss genau einmal nachgeschoben worden sein"
    # Der Nachschub landet als User-Nachricht im Verlauf.
    assert backend.sent[1][-1]["role"] == "user"
    assert "autonom" in backend.sent[1][-1]["content"]


def test_loop_mode_haelt_das_budget_ein():
    """Ein Modell, das nie FERTIG sagt, darf den Loop nicht endlos treiben."""
    backend = RecordingBackend([_antwort("Und weiter?")])
    runtime = ChatRuntime(backend, auto_continue=2)
    answer = run(runtime.process("Bau etwas", chat_id="auto-budget"))
    assert answer == "Und weiter?"
    assert len(backend.sent) == 3, "1 Aufruf + genau 2 Nachschübe"


def test_ziel_wird_genau_einmal_gegengeprueft():
    backend = RecordingBackend([_antwort("FERTIG")])
    runtime = ChatRuntime(backend, auto_continue=5, goal="Alle 20 Punkte umgesetzt")
    answer = run(runtime.process("Bau etwas", chat_id="auto-goal"))
    assert answer == "FERTIG"
    assert len(backend.sent) == 2, "genau eine Gegenprüfung, danach Schluss"
    pruefung = backend.sent[1][-1]["content"]
    assert "Alle 20 Punkte umgesetzt" in pruefung, "das Ziel muss in der Prüfung stehen"


def test_fertig_ohne_ziel_beendet_sofort():
    backend = RecordingBackend([_antwort("fertig")])
    runtime = ChatRuntime(backend, auto_continue=5)
    answer = run(runtime.process("Bau etwas", chat_id="auto-fertig"))
    assert answer == "fertig"
    assert len(backend.sent) == 1, "ohne Ziel gibt es nichts gegenzuprüfen"


@pytest.mark.parametrize("budget, expected_status, expected_calls", [
    (1, RunStatus.AUTO_LIMIT, 2),
    (2, RunStatus.COMPLETED, 3),
    (3, RunStatus.COMPLETED, 3),
])
def test_incomplete_goal_check_resumes_only_with_remaining_budget(
    budget, expected_status, expected_calls,
):
    backend = RecordingBackend([
        _antwort("FERTIG"), _antwort("One item is still missing"), _antwort("FERTIG"),
    ])
    runtime = ChatRuntime(backend, auto_continue=budget, goal="Check all items")
    result = run(runtime.process_result("Checklist", chat_id="post-check"))

    assert result.status == expected_status
    assert result.answer == ("FERTIG" if budget >= 2 else "One item is still missing")
    assert len(backend.sent) == expected_calls
    assert backend.sent[1][-1] == {
        "role": "user", "content": runtime.GOAL_CHECK.format(goal=runtime.goal),
    }
    if budget >= 2:
        assert backend.sent[2][-1] == {"role": "user", "content": runtime.AUTO_NUDGE}
    final_messages = backend.sent[-1]
    assert sum(m["content"] == runtime.GOAL_CHECK.format(goal=runtime.goal)
               for m in final_messages) == 1


def test_repeated_completion_after_an_incomplete_check_does_not_check_again():
    backend = RecordingBackend([_antwort("FERTIG"), _antwort("Still working")])
    runtime = ChatRuntime(backend, auto_continue=3, goal="All items")
    # Repeating mock responses: FERTIG -> work -> FERTIG. The second FERTIG
    # ends the run without checking again, even though budget remains.
    result = run(runtime.process_result("Checklist", chat_id="once"))
    assert result.status == RunStatus.COMPLETED
    assert len(backend.sent) == 3
    assert backend.sent[2][-1]["content"] == runtime.AUTO_NUDGE


def test_tool_round_does_not_consume_the_goal_check_budget():
    executed = []
    registry = ToolRegistry()
    registry.register(tool_def("record", "record", {}),
                      lambda name, args, mode, policy: executed.append(name) or "recorded")
    backend = RecordingBackend([
        {"content": "", "tool_calls": [{"id": "record-1", "function": {
            "name": "record", "arguments": {},
        }}], "raw_message": {"role": "assistant", "content": "", "tool_calls": []}},
        _antwort("FERTIG"), _antwort("FERTIG"),
    ])
    runtime = ChatRuntime(backend, registry=registry, max_tool_rounds=1,
                          auto_continue=1, goal="Record one item")
    result = run(runtime.process_result("Record", chat_id="tool-and-goal"))
    assert result.status == RunStatus.COMPLETED
    assert executed == ["record"]
    assert len(backend.sent) == 3
    assert backend.sent[1][-1] == {"role": "tool", "content": "recorded"}
    assert backend.sent[2][-1]["content"] == runtime.GOAL_CHECK.format(goal=runtime.goal)


def test_goal_without_auto_continue_preserves_default_single_response():
    backend = RecordingBackend([_antwort("FERTIG")])
    runtime = ChatRuntime(backend, goal="Not checked with the default zero budget")
    result = run(runtime.process_result("Checklist", chat_id="default-goal"))
    assert result.status == RunStatus.COMPLETED
    assert len(backend.sent) == 1


def test_goal_and_budget_reset_on_the_next_turn_of_the_same_chat():
    backend = RecordingBackend([
        _antwort("FERTIG"), _antwort("FERTIG"),
        _antwort("FERTIG"), _antwort("FERTIG"),
    ])
    runtime = ChatRuntime(backend, auto_continue=1, goal="Each turn")

    async def scenario():
        return [await runtime.process_result(text, chat_id="same") for text in ("First", "Second")]

    results = run(scenario())
    assert all(result.status == RunStatus.COMPLETED for result in results)
    assert len(backend.sent) == 4
    check = runtime.GOAL_CHECK.format(goal=runtime.goal)
    assert backend.sent[1][-1]["content"] == check
    assert backend.sent[3][-1]["content"] == check
    # Synthetic prompts are invocation-local, not saved as conversation history.
    assert sum(m["content"] == check for m in backend.sent[3]) == 1


def test_parallel_chats_keep_separate_budgets_goal_checks_and_messages():
    class BarrierBackend(MockBackend):
        def __init__(self):
            self.barrier = asyncio.Barrier(2)
            self.sent = {"chat-a": [], "chat-b": []}
            self.responses = {
                "chat-a": ["Working A", "FERTIG", "Missing A", "FERTIG"],
                "chat-b": ["FERTIG", "Missing B", "Working B", "FERTIG"],
            }

        async def chat(self, messages, tools=None, think=True, model=None):
            chat = next(m["content"] for m in messages if m["role"] == "user")
            index = len(self.sent[chat])
            self.sent[chat].append(deepcopy(messages))
            # Both calls must reach every step, with no scheduling sleeps or network.
            await self.barrier.wait()
            return _antwort(self.responses[chat][index])

    async def scenario():
        backend = BarrierBackend()
        runtime = ChatRuntime(backend, auto_continue=3, goal="Shared configuration, local state")
        results = await asyncio.wait_for(asyncio.gather(
            runtime.process_result("chat-a", chat_id="a"),
            runtime.process_result("chat-b", chat_id="b"),
        ), timeout=3)
        return backend, runtime, results

    backend, runtime, results = run(scenario())
    assert all(result.status == RunStatus.COMPLETED for result in results)
    check = runtime.GOAL_CHECK.format(goal=runtime.goal)
    expected_prompts = {
        "chat-a": [runtime.AUTO_NUDGE, check, runtime.AUTO_NUDGE],
        "chat-b": [check, runtime.AUTO_NUDGE, runtime.AUTO_NUDGE],
    }
    for chat, calls in backend.sent.items():
        other = "chat-b" if chat == "chat-a" else "chat-a"
        assert len(calls) == 4
        assert [call[-1]["content"] for call in calls[1:]] == expected_prompts[chat]
        assert [m["content"] for m in calls[-1] if m["role"] == "assistant"] == (
            backend.responses[chat][:-1]
        )
        assert sum(m["content"] == check for m in calls[-1]) == 1
        assert all(other not in m["content"] for call in calls for m in call)


def test_custom_async_tool_dispatcher_overrides_default_thread_path():
    dispatched = []

    async def custom_dispatcher(registry, name, args, mode):
        dispatched.append((name, dict(args), mode.value))
        return f"async:{args.get('msg', '')}"

    registry = ToolRegistry()
    registry.register(
        definition=tool_def("echo_tool", "Gibt Text zurück", {"msg": {"type": "string"}}, ["msg"]),
        handler=lambda name, args, mode, policy: "sync-unused",
    )
    backend = MockBackend([
        {
            "content": "",
            "tool_calls": [{"function": {"name": "echo_tool", "arguments": {"msg": "ok"}}}],
            "raw_message": {"role": "assistant", "content": ""},
        },
        {"content": "Fertig.", "tool_calls": None, "raw_message": {}},
    ])
    runtime = ChatRuntime(backend, registry=registry, tool_dispatcher=custom_dispatcher)
    answer = run(runtime.process("Test", chat_id="custom-dispatch"))
    assert answer == "Fertig."
    assert dispatched == [("echo_tool", {"msg": "ok"}, "safe")]


def test_non_callable_tool_dispatcher_fails_closed():
    backend = MockBackend([{"content": "ok", "tool_calls": None, "raw_message": {}}])
    with pytest.raises(TypeError, match="tool_dispatcher"):
        ChatRuntime(backend, tool_dispatcher="not-callable")
