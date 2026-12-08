# Unattended runs and planning

`ChatRuntime.process(text, chat_id)` still returns a string. Hosts needing an
unambiguous execution outcome can use `await runtime.process_result(text,
chat_id)`, which returns `RunResult(answer, status)`. `RunStatus` distinguishes
`completed`, `backend_error`, `tool_error`, `policy_error`, `input_limit`,
`tool_limit`, `auto_limit` and `unknown`. `RunResult.ok` means the runtime reached
a normal terminal response; it does not certify that the model's work is correct.
Exceptions in custom host/storage code and cancellation can still propagate.
ToolProvider continues to return strings: arbitrary custom-tool error text is
not interpreted as a structured exception. Tools needing stronger reporting
should raise or report errors through their host's structured interface.

Loop mode remains opt-in through `auto_continue=N`. Completion requires a whole
response of `FERTIG` (case-insensitive, surrounding whitespace and one trailing
`.` or `!` accepted). Negations, quotes and sentences containing that word do
not stop the loop. Intermediate assistant responses are retained before each
nudge. A configured goal check uses the same finite continuation budget; if the
budget ends before that check or before a final acknowledgement, `status` is
`auto_limit`, even when `answer` contains a completion claim. Defaults preserve
the old one-response behavior. Loop mode operates on the runtime's tool loop;
backends managing their own tools retain their existing direct execution path.

## Planning with an existing store

```python
from miles201_chat import ChatRuntime
from miles201_chat.plan import plan, register_task_tools
from miles201_chat.taskstore import SQLiteTaskStore

store = SQLiteTaskStore()  # or any original add/list/done TaskStore adapter
runtime = ChatRuntime(backend)
register_task_tools(runtime.registry, store)
result = await plan(runtime, "Build the interface", store, category="interface")
if result.ok:
    for task in result.tasks:
        print(task.id, task.description)
else:
    print(result.run.status, result.issues, result.without_description)
```

`PlanResult` now exposes three separate dimensions:

- `run`: the structured `RunResult`. A runtime providing only `process()` has
  status `unknown`; the model's wording cannot manufacture a successful status.
- `packages_ok`: the previous package-quality predicate: at least one package
  and no blank descriptions. It does not prove that nonblank descriptions
  contain sufficient reading instructions or that the complete brief is covered.
- `issues`: task-tool/store failures, unavailable creation receipts, or missing
  or failed store readback. Codes include `task_tool_error`, `task_store_error`,
  `task_readback_error` and `task_readback_missing`; absent receipts include an
  integration hint naming the required hook.

`ok` requires all three: `run.ok`, `packages_ok` and no issues. Existing
`PlanResult(tasks, answer)` construction remains valid but its run status is
unknown; use `packages_ok` when intentionally evaluating package quality alone.
The proposed min/max task counts are instructions to the model, not enforced
cardinality guarantees. Failed tool attempts remain visible even if a later
attempt succeeds, so the host can inspect partial work before accepting it.

`plan()` captures successful creation IDs in an invocation-local context and
reads back their canonical values from the store. It never attributes unrelated
concurrent inserts by comparing global snapshots. Category selects which of
the captured tasks belong to this plan. Normalization by the adapter is preserved.
`TaskStore` still requires only `add`, `list`, and `done`, with unchanged signatures.
SQLite offers optional `get_tasks(ids)` readback; legacy adapters are queried
with increasing list limits until the captured IDs are found or the response
shows that readback is incomplete. A capped adapter that cannot expose a captured
ID yields `task_readback_missing`, never invented task values or a successful plan.

Hosts with an existing `ChatRuntime.process()` override keep that execution
path. If they have not also overridden `process_result()`, the inherited method
is not used to bypass their customization; planning reports status `unknown`.
They can implement `process_result()` to provide an explicit `RunResult`.

## Hosts owning their task tools

Do not register duplicate task tools. Add this hook immediately after the
existing tool successfully creates a task:

```python
from miles201_chat.plan import record_task_created

task_id = store.add(title, description=description, category=category)
record_task_created(store, task_id)
```

Pass the same store object given to `plan()`. The hook is a no-op outside a
planning invocation or for another store. `register_task_tools` includes it
automatically. `asyncio.to_thread` propagates the context; hosts using a raw
executor must propagate it with `contextvars.copy_context().run`. Without
receipts, planning returns an explicit integration issue and cannot claim which
tasks were created; it does not fall back to an unsafe global snapshot.
The capture is reset in `finally`, including exceptions and cancellation.
Cancellation cannot undo a store commit already in progress on a worker thread;
the host remains responsible for reconciling that interrupted work.

`SQLiteTaskStore.ready(category=...)` evaluates one complete store snapshot.
Its candidate filter respects category, while dependencies are resolved against
all categories. Completed history no longer hides new tasks behind a top-N cap.
This is a readiness query, not an atomic scheduling claim; concurrent runners
still need their host's claim/lease protocol.
