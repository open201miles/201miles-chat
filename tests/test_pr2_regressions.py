"""Regression probes reproduced on PR head 70e1694 (T-20260906-157208586)."""
import asyncio
import copy
from concurrent.futures import ThreadPoolExecutor

import pytest

from miles201_chat.backend import ModelBackend
from miles201_chat.plan import plan, register_task_tools, record_task_created
from miles201_chat.runtime import ChatRuntime, RunStatus
from miles201_chat.taskstore import SQLiteTaskStore, Task, TaskStore
from miles201_chat.tools import ToolRegistry


class SequenceBackend(ModelBackend):
    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    async def chat(self, messages, **kwargs):
        self.sent.append(copy.deepcopy(messages))
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def get_default_model(self):
        return "deterministic-review-mock"

    def list_models(self):
        return [self.get_default_model()]


def reply(text):
    return {"content": text, "tool_calls": None,
            "raw_message": {"role": "assistant", "content": text}}


def add_task(title, category="demo"):
    return {"content": "", "tool_calls": [{"id": title, "function": {
        "name": "task_add", "arguments": {
            "title": title, "category": category, "description": "Read core.py"}}}],
        "raw_message": {"role": "assistant", "content": ""}}


def runtime_with_store(backend, store):
    registry = ToolRegistry()
    register_task_tools(registry, store)
    return ChatRuntime(backend, registry=registry)


def test_negative_completion_phrase_does_not_stop_loop():
    backend = SequenceBackend([reply("Noch nicht fertig; der zweite Teil fehlt."), reply("FERTIG")])
    runtime = ChatRuntime(backend, auto_continue=3)
    answer = asyncio.run(runtime.process("Implement both parts", "negative"))
    assert answer == "FERTIG", (answer, len(backend.sent))


def test_nudge_preserves_assistant_progress_in_next_request():
    progress = "Part A uses schema Z. Next I will implement B with that schema."
    backend = SequenceBackend([reply(progress), reply("FERTIG")])
    runtime = ChatRuntime(backend, auto_continue=3)
    asyncio.run(runtime.process("Implement A and B", "history"))
    assert {"role": "assistant", "content": progress} in backend.sent[1], backend.sent[1]


class ConcurrentPlanningBackend(SequenceBackend):
    async def chat(self, messages, **kwargs):
        await asyncio.sleep(0)  # both callers take their initial store snapshot
        if messages[-1]["role"] == "tool":
            return reply("FERTIG")
        brief = messages[-1]["content"].split("--- AUFTRAG ---", 1)[1].strip()
        return add_task(brief)


def test_parallel_plans_on_default_session_return_only_own_tasks():
    store = SQLiteTaskStore()
    runtime = runtime_with_store(ConcurrentPlanningBackend([]), store)

    async def run():
        return await asyncio.gather(
            plan(runtime, "A", store, category="demo"),
            plan(runtime, "B", store, category="demo"))

    try:
        results = asyncio.run(run())
        actual = [[t.title for t in result.tasks] for result in results]
        assert actual == [["A"], ["B"]], actual
    finally:
        store.close()


def test_plan_reports_new_task_after_1000_historical_rows():
    store = SQLiteTaskStore()
    try:
        for n in range(1000):
            store.done(store.add(f"old-{n}", category="demo"))
        runtime = runtime_with_store(SequenceBackend([add_task("new"), reply("FERTIG")]), store)
        result = asyncio.run(plan(runtime, "new work", store, category="demo"))
        assert [t.title for t in result.tasks] == ["new"], (
            result, [t.title for t in store.list(category="demo")])
    finally:
        store.close()


def test_ready_does_not_starve_after_1000_completed_tasks():
    store = SQLiteTaskStore()
    try:
        for n in range(1000):
            store.done(store.add(f"old-{n}", category="demo"))
        tid = store.add("runnable", category="demo")
        assert [t.id for t in store.ready(category="demo")] == [tid]
    finally:
        store.close()


def test_ready_resolves_completed_dependency_in_another_category():
    store = SQLiteTaskStore()
    try:
        dep = store.add("shared setup", category="shared")
        store.done(dep)
        tid = store.add("app", category="demo", depends_on=str(dep))
        assert [t.id for t in store.ready(category="demo")] == [tid]
    finally:
        store.close()


def test_plan_does_not_report_ok_after_backend_failure_mid_plan():
    store = SQLiteTaskStore()
    try:
        backend = SequenceBackend([add_task("only part one"), RuntimeError("backend unavailable")])
        result = asyncio.run(plan(runtime_with_store(backend, store), "three parts", store, category="demo"))
        assert not result.ok, result
    finally:
        store.close()


def test_sqlite_store_threaded_writes_are_unique_and_complete():
    store = SQLiteTaskStore()
    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = list(pool.map(lambda n: store.add(f"task-{n}", category="threaded"), range(160)))
        assert len(set(ids)) == 160
        assert len(store.list(category="threaded", limit=200)) == 160
    finally:
        store.close()


def test_disk_store_reopens_and_parameterizes_input(tmp_path):
    path = tmp_path / "tasks.sqlite"
    store = SQLiteTaskStore(path)
    title = "x'); DROP TABLE miles201_tasks; --"
    tid = store.add(title, category="quoted ' category")
    store.close()
    store = SQLiteTaskStore(path)
    try:
        assert store.list(category="quoted ' category")[0].title == title
        assert store.done(tid)
        assert not store.list()
    finally:
        store.close()


def test_parallel_runtime_goal_check_state_is_local():
    class Backend(SequenceBackend):
        async def chat(self, messages, **kwargs):
            await asyncio.sleep(0)
            self.sent.append(copy.deepcopy(messages))
            return reply("FERTIG")

    backend = Backend([])
    runtime = ChatRuntime(backend, auto_continue=3, goal="Verify all results")

    async def run():
        return await asyncio.gather(runtime.process("A", "A"), runtime.process("B", "B"))

    assert asyncio.run(run()) == ["FERTIG", "FERTIG"]
    assert len(backend.sent) == 4
    assert sum("Verify all results" in msg[-1]["content"] for msg in backend.sent) == 2


@pytest.mark.parametrize("text", [
    "unfertig", "Nicht FERTIG", 'Das Wort "FERTIG" ist der Marker.',
    "FERTIG?", "FERTIG mit A, B fehlt", "x" * 250 + "FERTIG", "FERTIG\naber nicht alles",
])
def test_only_standalone_done_marker_stops(text):
    backend = SequenceBackend([reply(text), reply("FERTIG")])
    result = asyncio.run(ChatRuntime(backend, auto_continue=2).process_result("go", "c"))
    assert result.status == RunStatus.COMPLETED
    assert len(backend.sent) == 2


@pytest.mark.parametrize("text", [" fertig ", "Fertig.", "FERTIG!"])
def test_standalone_done_marker_accepts_case_and_punctuation(text):
    backend = SequenceBackend([reply(text)])
    result = asyncio.run(ChatRuntime(backend, auto_continue=2).process_result("go", "c"))
    assert result.ok and result.answer == text


def test_goal_check_has_budget_and_cannot_claim_unchecked_completion():
    backend = SequenceBackend([reply("Working"), reply("FERTIG")])
    result = asyncio.run(ChatRuntime(backend, auto_continue=1, goal="Verify").process_result("go", "c"))
    assert result.status == RunStatus.AUTO_LIMIT
    assert result.answer == "FERTIG"
    assert len(backend.sent) == 2


def test_tool_limit_is_structured_without_changing_legacy_answer():
    backend = SequenceBackend([add_task("one")])
    runtime = ChatRuntime(backend, max_tool_rounds=0)
    result = asyncio.run(runtime.process_result("go", "c"))
    assert result.status == RunStatus.TOOL_LIMIT
    assert result.answer == "(Max Tool-Runden erreicht)"


def test_input_limit_never_calls_backend():
    backend = SequenceBackend([])
    runtime = ChatRuntime(backend)
    result = asyncio.run(runtime.process_result("x" * (runtime.MAX_MESSAGE_CHARS + 1), "c"))
    assert result.status == RunStatus.INPUT_LIMIT
    assert backend.sent == []


def test_legitimate_error_wording_is_not_parsed_as_failure():
    text = "Backend-Fehler: this is the documentation heading, not an error."
    result = asyncio.run(ChatRuntime(SequenceBackend([reply(text)])).process_result("go", "c"))
    assert result.ok and result.answer == text


class LegacyNormalizingStore:
    """Only the original public protocol; no get_tasks/get/offset extensions."""
    def __init__(self):
        self.tasks = []

    def add(self, title, *, description="", category="", priority="P3", depends_on=""):
        tid = len(self.tasks) + 1
        self.tasks.append(Task(tid, title.upper(), description.upper(), category,
                               "P2", "open", depends_on))
        return tid

    def list(self, *, category=None, only_open=True, limit=100):
        return [t for t in self.tasks if (category is None or t.category == category)
                and (not only_open or t.is_open)][:limit]

    def done(self, task_id):
        return False


def test_original_protocol_reads_canonical_values_after_large_history():
    store = LegacyNormalizingStore()
    assert isinstance(store, TaskStore)
    for n in range(1500):
        store.add(f"history-{n}", category="demo")
    runtime = runtime_with_store(SequenceBackend([add_task("new"), reply("FERTIG")]), store)
    result = asyncio.run(plan(runtime, "new", store, category="demo"))
    assert result.ok
    assert result.tasks == [Task(1501, "NEW", "READ CORE.PY", "demo", "P2")]


def test_clamped_legacy_adapter_reports_missing_readback_not_success():
    class Clamped(LegacyNormalizingStore):
        def list(self, **kwargs):
            kwargs["limit"] = min(kwargs.get("limit", 100), 100)
            return super().list(**kwargs)

    store = Clamped()
    for n in range(100):
        store.add(str(n), category="demo")
    runtime = runtime_with_store(SequenceBackend([add_task("new"), reply("FERTIG")]), store)
    result = asyncio.run(plan(runtime, "new", store, category="demo"))
    assert not result.ok
    assert "task_readback_missing" in result.issues


def test_host_custom_task_tools_use_optional_receipt_hook():
    store = LegacyNormalizingStore()
    registry = ToolRegistry()

    def add(name, args, mode, policy):
        tid = store.add(**args)
        record_task_created(store, tid)
        return "created"

    from miles201_chat.tools import tool_def
    registry.register(tool_def("task_add", "host-owned", {}), add)
    runtime = ChatRuntime(SequenceBackend([add_task("host"), reply("FERTIG")]), registry=registry)
    result = asyncio.run(plan(runtime, "host", store, category="demo"))
    assert result.ok
    assert result.tasks[0].title == "HOST"


def test_host_missing_hook_is_visible_not_global_snapshot_fallback():
    store = LegacyNormalizingStore()
    registry = ToolRegistry()
    from miles201_chat.tools import tool_def
    registry.register(tool_def("task_add", "host-owned", {}),
                      lambda name, args, mode, policy: store.add(**args))
    runtime = ChatRuntime(SequenceBackend([add_task("host"), reply("FERTIG")]), registry=registry)
    result = asyncio.run(plan(runtime, "host", store, category="demo"))
    assert not result.ok and not result.tasks
    assert "record_task_created" in result.issues[0]
    assert len(store.tasks) == 1  # no false assertion that nothing was written


def test_successful_package_then_store_error_is_not_an_ok_plan():
    class FailingStore(LegacyNormalizingStore):
        def add(self, *args, **kwargs):
            if self.tasks:
                raise OSError("disk full")
            return super().add(*args, **kwargs)

    store = FailingStore()
    runtime = runtime_with_store(SequenceBackend([
        add_task("first"), add_task("second"), reply("FERTIG")]), store)
    result = asyncio.run(plan(runtime, "two", store, category="demo"))
    assert result.run.ok and result.packages_ok
    assert not result.ok and "task_store_error" in result.issues


def test_failed_readback_retains_runtime_status_and_exposes_issue():
    class BrokenReadback(LegacyNormalizingStore):
        def list(self, **kwargs):
            raise OSError("read failed")

    store = BrokenReadback()
    runtime = runtime_with_store(SequenceBackend([add_task("new"), reply("FERTIG")]), store)
    result = asyncio.run(plan(runtime, "new", store, category="demo"))
    assert result.run.ok and not result.ok
    assert "task_readback_error" in result.issues


@pytest.mark.asyncio
async def test_cancelled_plan_resets_context_and_next_plan_is_isolated():
    import miles201_chat.plan as plan_module

    entered = asyncio.Event()

    class CancelRuntime:
        async def process(self, *args):
            entered.set()
            await asyncio.Event().wait()

    store = LegacyNormalizingStore()
    task = asyncio.create_task(plan(CancelRuntime(), "cancel", store, category="demo"))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert plan_module._capture.get() is None
    record_task_created(store, store.add("outside", category="demo"))
    runtime = runtime_with_store(SequenceBackend([add_task("new"), reply("FERTIG")]), store)
    result = await plan(runtime, "new", store, category="demo")
    assert result.ok and [t.title for t in result.tasks] == ["NEW"]


@pytest.mark.asyncio
async def test_exception_resets_capture_in_same_task():
    import miles201_chat.plan as plan_module

    class FailingRuntime:
        async def process(self, *args):
            raise ValueError("host failed")

    with pytest.raises(ValueError, match="host failed"):
        await plan(FailingRuntime(), "fail", LegacyNormalizingStore(), category="demo")
    assert plan_module._capture.get() is None


def test_legacy_runtime_has_unknown_status_but_canonical_tasks():
    store = LegacyNormalizingStore()

    class LegacyRuntime:
        async def process(self, *args):
            record_task_created(store, store.add("new", description="read", category="demo"))
            return "FERTIG"

    result = asyncio.run(plan(LegacyRuntime(), "new", store, category="demo"))
    assert result.packages_ok and not result.ok
    assert result.run.status == RunStatus.UNKNOWN


def test_ready_covers_missing_dependencies_and_priority_order():
    store = SQLiteTaskStore()
    try:
        late = store.add("late", priority="P4", category="demo")
        early = store.add("early", priority="P1", category="demo")
        store.add("missing", category="demo", depends_on="99999")
        assert [t.id for t in store.ready(category="demo")] == [early, late]
        assert store.get_tasks(set()) == []
    finally:
        store.close()


def test_subclass_process_override_is_honored_without_fake_status():
    store = LegacyNormalizingStore()

    class HostRuntime(ChatRuntime):
        async def process(self, text, chat_id):
            record_task_created(store, store.add("host path", description="read", category="demo"))
            return "custom host result"

    backend = SequenceBackend([])
    result = asyncio.run(plan(HostRuntime(backend), "go", store, category="demo"))
    assert result.answer == "custom host result"
    assert result.packages_ok and result.run.status == RunStatus.UNKNOWN
    assert backend.sent == []


@pytest.mark.asyncio
async def test_parallel_different_chat_ids_do_not_mix_receipts():
    store = LegacyNormalizingStore()
    runtime = runtime_with_store(ConcurrentPlanningBackend([]), store)
    a, b = await asyncio.gather(
        plan(runtime, "A", store, category="demo", chat_id="a"),
        plan(runtime, "B", store, category="demo", chat_id="b"),
    )
    assert [t.title for t in a.tasks] == ["A"]
    assert [t.title for t in b.tasks] == ["B"]
    assert a.ok and b.ok


def test_task_quality_is_separate_from_backend_status():
    store = LegacyNormalizingStore()
    backend = SequenceBackend([add_task("partial"), RuntimeError("offline")])
    result = asyncio.run(plan(runtime_with_store(backend, store), "go", store, category="demo"))
    assert result.packages_ok and not result.ok
    assert result.run.status == RunStatus.BACKEND_ERROR


def test_closed_store_errors_are_recorded_without_parsing_tool_text():
    store = SQLiteTaskStore()
    store.close()
    backend = SequenceBackend([add_task("new"), reply("FERTIG")])
    result = asyncio.run(plan(runtime_with_store(backend, store), "go", store, category="demo"))
    assert not result.ok and "task_store_error" in result.issues
