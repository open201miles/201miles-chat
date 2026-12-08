<img src="assets/banner.png" width="100%" alt="201miles-chat banner">

# 201miles-chat

English | [Deutsch](README_de.md)

[![Version](https://img.shields.io/badge/version-0.3.3-blue.svg)](pyproject.toml)
[![CI Tests](https://img.shields.io/badge/CI-GitHub%20Actions-brightgreen.svg)](.github/workflows/ci.yml)
[![Pytest Suite](https://img.shields.io/badge/tests-248%20passed%20%7C%20100%25-brightgreen.svg)](tests/)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](pyproject.toml)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey.svg)](pyproject.toml)
[![Architecture](https://img.shields.io/badge/architecture-100%25%20Local--First%20%7C%20Zero--Egress-success.svg)](#6-governance--runtime-invariants)
[![Security](https://img.shields.io/badge/security-Dual--Mode%20Policy%20%7C%20Safe%20vs%20Full-informational.svg)](SECURITY.md)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Attribution](https://img.shields.io/badge/attribution-NOTICE-blue.svg)](NOTICE)
[![Ecosystem](https://img.shields.io/badge/ecosystem-open201miles-blueviolet.svg)](https://github.com/open201miles)
[![LLMs Context](https://img.shields.io/badge/llms.txt-ready-blue.svg)](llms.txt)
[![Third-Party Licenses](https://img.shields.io/badge/licenses-third--party%20audited-brightgreen.svg)](THIRD_PARTY_LICENSES.md)
[![Level 1 SBOM](https://img.shields.io/badge/Level%201%20SBOM-Text%20Companion-brightgreen.svg)](THIRD_PARTY_LICENSES.txt)
[![Contributing](https://img.shields.io/badge/contributing-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![Last Checked](https://img.shields.io/badge/last%20checked-2026--11--01-informational.svg)](llms.txt)

> **Backend-agnostic Python chat runtime with isolated sessions, model adapters, dual-mode security, and bounded tool execution for local-first agent systems.**

---

## Quick Navigation

1. [Executive Overview](#1-executive-overview)
2. [Core Capabilities & Primitives](#2-core-capabilities--primitives)
3. [Dual-Mode Security Architecture](#3-dual-mode-security-architecture)
4. [System Architecture Flowchart & ASCII Topology](#4-system-architecture-flowchart--ascii-topology)
5. [End-to-End Chat & Tool Lifecycle](#5-end-to-end-chat--tool-lifecycle)
6. [Governance & Runtime Invariants](#6-governance--runtime-invariants)
7. [Sibling Ecosystem Matrix](#7-sibling-ecosystem-matrix)
8. [Installation & Requirements](#8-installation--requirements)
9. [Quickstart Guide](#9-quickstart-guide)
10. [Plugin Tools & Provider Protocol](#10-plugin-tools--provider-protocol)
11. [Storage & Persistence](#11-storage--persistence)
12. [Security Policy & Trust Model](#12-security-policy--trust-model)
13. [Verification & CI Testing](#13-verification--ci-testing)
14. [Changelog & Provenance](#14-changelog--provenance)
15. [Target Personas & Discoverability](#15-target-personas--discoverability)
16. [Third-Party Licenses & Transparency](#16-third-party-licenses--transparency)
17. [Statutory Disclaimer & Security Response SLA](#17-statutory-disclaimer--security-response-sla)
18. [Competitive Differentiation Matrix & Alternatives](#18-competitive-differentiation-matrix--alternatives)

---

<a id="sec-01"></a>
<a id="executive-overview"></a>
## 1. Executive Overview

`201miles-chat` is a lightweight, backend-agnostic chat orchestration runtime designed for local-first, privacy-preserving, and sovereign agent ecosystems.

Unlike monolithic AI frameworks that impose heavy web frameworks (such as FastAPI) or enforce proprietary cloud dependencies, `201miles-chat` functions as an embeddable, modular Python library. It can be integrated seamlessly into `201miles`, system tray applications, terminal CLIs, or background worker nodes.

The runtime encapsulates model communication, turn serialization, multi-round autonomous tool calling, context window management, and session state persistence while maintaining a strict, non-bypassable security boundary between untrusted model outputs and operating system resources.

---

<a id="sec-02"></a>
<a id="core-capabilities--primitives"></a>
## 2. Core Capabilities & Primitives

- **Model Agnosticism:** Native, swappable adapters for local inference (Ollama), OpenAI-compatible REST endpoints, Anthropic Claude, and restricted sandboxed CLI environments (such as Codex).
- **Turn Serialization:** Per-chat asyncio mutex guarantees strictly serialized execution turns per `chat_id`, preventing race conditions and corrupted history.
- **Pure Inference Queue Policy:** `select_next_ticket` selects FIFO candidates and gives waiting background work a turn after at most three foreground selections. It evaluates the host-provided global snapshot across one or more already validated model targets; the host still owns queue state, process coordination, resource admission, cancellation, and model dispatch.
- **Bounded Tool-Use Loop:** Autonomous tool execution with rigorous runaway protection: maximum 16 tool calls per turn and an enforced ceiling on autonomous tool rounds.
- **Offloaded Synchronous Dispatch:** Synchronous tool handlers are automatically offloaded to worker threads via `asyncio.to_thread`, keeping the async event loop responsive.
- **Pluggable Tool Provider Architecture:** Decoupled `ToolProvider` protocol allowing host applications to bring their own tool surfaces or use the built-in `ToolRegistry`.
- **Injectable Session Storage:** Decoupled `ChatStore` protocol supporting lightweight in-memory storage or high-performance SQLite storage with Write-Ahead Logging (WAL).

---

<a id="sec-03"></a>
<a id="dual-mode-security-architecture"></a>
## 3. Dual-Mode Security Architecture

`201miles-chat` operates under a non-negotiable dual-mode safety model:

```
                            ┌─────────────────────────────────┐
                            │      User / Host Execution      │
                            └────────────────┬────────────────┘
                                             │
                       Mode Verification via as_mode() [Fail-Closed]
                                             │
                    ┌────────────────────────┴────────────────────────┐
                    ▼                                                 ▼
          ┌───────────────────┐                             ┌───────────────────┐
          │     Safe Mode     │                             │     Full Mode     │
          │  Default / Guarded│                             │  Explicit Opt-In  │
          └─────────┬─────────┘                             └─────────┬─────────┘
                    │                                                 │
    ┌───────────────┴───────────────┐                                 │
    ▼                               ▼                                 ▼
[Safe Shell]                 [Network Fetch]                 [Unrestricted Tools]
• Read-only allowlist        • SSRF protection               • Arbitrary shell
• Argument vectors only      • Blocks loopback & RFC-1918    • Full file mutation
• Shell-free file readers    • Strips credentials in URL     • Host-level trust
```

- **Safe Mode (Default):** Restricts execution to bounded read-only operations. Shell commands are restricted to an immutable allowlist executed without shell interpolation. Network fetching validates initial URLs and all redirects against RFC-1918 private subnets, link-local, and loopback destinations.
- **Full Mode (Explicit Opt-In):** Provides unconstrained file modification and shell capabilities for administrative workloads. Full mode requires deliberate configuration and is an explicit trust decision.
- **Fail-Closed Mode Resolution:** All mode arguments undergo strict validation via `as_mode()`. Any unknown, misspelled, or ambiguous mode string immediately raises a fatal exception instead of silently falling back to a permissive state.

---

<a id="sec-04"></a>
<a id="system-architecture-flowchart--ascii-topology"></a>
## 4. System Architecture Flowchart & ASCII Topology

```mermaid
flowchart TD
    subgraph CLIENTS["1. Host Applications & Clients"]
        CORE["201miles"]
        TRAY["Desktop Tray App"]
        CLI_HOST["CLI Assistant"]
        AGENT["Autonomous Agent Node"]
    end

    subgraph RUNTIME["2. ChatRuntime Core Engine"]
        MUTEX["Per-Chat Turn Serializer (Asyncio Lock)"]
        CTX["Context Window Compactor"]
        LOOP["Bounded Tool Loop Engine (Max Rounds)"]
        CONV["Conversation State Manager"]
        MUTEX --> CTX --> LOOP --> CONV
    end

    subgraph SECURITY["3. Dual-Mode Security Perimeter"]
        POL["SafetyPolicy (Safe vs Full)"]
        COERCE["as_mode() Fail-Closed Validator"]
        SSRF["SSRF & Private IP Filter"]
        WHITELIST["Safe-Shell Process Allowlist"]
        POL --> COERCE
        POL --> SSRF
        POL --> WHITELIST
    end

    subgraph BACKENDS["4. Universal Model Backends"]
        OLLAMA["OllamaBackend (Local First)"]
        OPENAI["OpenAIBackend (REST API)"]
        ANTHROPIC["AnthropicBackend (Messages API)"]
        CLI_BE["CLIBackend (Restricted Codex/Claude)"]
    end

    subgraph TOOLS["5. Tool Execution Layer"]
        PROTO["ToolProvider Protocol"]
        REGISTRY["ToolRegistry"]
        SAFE_TOOLS["Built-in Safe Tools (read, grep, glob, web_fetch)"]
        CUSTOM_TOOLS["Host-Injected Custom Tools"]
        EVIDENCE["Read Evidence Formatter (201miles.read-evidence.v1)"]
        THREAD["Offloaded Worker Thread Pool"]
        PROTO --> REGISTRY
        REGISTRY --> SAFE_TOOLS & CUSTOM_TOOLS
        SAFE_TOOLS --> EVIDENCE
        SAFE_TOOLS & CUSTOM_TOOLS --> THREAD
    end

    subgraph STORAGE["6. Storage & Persistence"]
        STORE_PROTO["ChatStore Protocol"]
        MEM_STORE["InMemoryChatStore"]
        SQLITE_STORE["SQLiteChatStore (WAL Mode)"]
        STORE_PROTO --> MEM_STORE
        STORE_PROTO --> SQLITE_STORE
    end

    CLIENTS --> RUNTIME
    RUNTIME <--> SECURITY
    RUNTIME <--> BACKENDS
    RUNTIME <--> TOOLS
    RUNTIME <--> STORAGE
```

### ASCII Architectural Topology Projection

```text
========================================================================================
[VIEW 1: HOST APPLICATION & CLIENT RUNTIMES]
----------------------------------------------------------------------------------------
 +----------------------+  +---------------------+  +--------------------------------+
 | 201miles Host     |  | Desktop Tray App    |  | Terminal CLI / Autonomous Node |
 | (Sovereign Shell)    |  | (PySide6 / Tkinter) |  | (Worker / Batch / Daemon)      |
 +----------+-----------+  +----------+----------+  +---------------+----------------+
            |                         |                             |
            +-------------------------+-----------------------------+
                                      | (process / async stream)
                                      v
========================================================================================
[VIEW 2: CHATRUNTIME SOVEREIGN CORE ENGINE]
----------------------------------------------------------------------------------------
 +------------------------------------------------------------------------------------+
 | ChatRuntime (src/miles201_chat/runtime.py)                                           |
 |                                                                                    |
 |  [Asyncio Lock]  ──> [Context Compactor] ──> [Bounded Tool Loop] ──> [History Store]
 |   Turn Mutex          Token Budgeting         Max 16 Calls / Turn    Append Turn   |
 |   per chat_id         Assistant-Authority     Max Round Ceiling      WAL-Committed |
 +-----------------------------+------------------------------------+-----------------+
                               |                                    |
                  (evaluates policy & mode)               (model dispatch)
                               v                                    v
========================================================================================
[VIEW 3: DUAL-MODE SECURITY PERIMETER]              [VIEW 4: UNIVERSAL BACKENDS]
-------------------------------------------------   ------------------------------------
 SafetyPolicy (src/miles201_chat/security.py)          ModelBackend (backend.py)
 +-----------------------------------------------+   +--------------------------------+
 | as_mode() [Fail-Closed Enum Coercion]         |   | OllamaBackend (Local-First)    |
 |                                               |   |   - Loopback 127.0.0.1:11434   |
 | Mode.SAFE (Default):                          |   |   - Keep-Alive Resolver Hook   |
 |   - Read-only allowlist without shell interp  |   | LMStudioBackend (Local Auto)   |
 |   - Anti-SSRF destination & redirect checks   |   | HermesBackend (XML Tool Call)  |
 |   - Loopback & RFC-1918 egress blocked        |   | AnthropicBackend (Messages API)|
 | Mode.FULL (Opt-In):                           |   | OpenAIBackend (REST API)       |
 |   - Unrestricted host commands & mutation     |   | CLIBackend (Sandboxed Subproc) |
 +-----------------------------------------------+   +--------------------------------+
========================================================================================
```

---

<a id="sec-05"></a>
<a id="end-to-end-chat--tool-lifecycle"></a>
## 5. End-to-End Chat & Tool Lifecycle

```mermaid
sequenceDiagram
    autonumber
    actor Host as Host Application
    participant Runtime as ChatRuntime
    participant Policy as SafetyPolicy
    participant Backend as ModelBackend
    participant Registry as ToolRegistry / Provider
    participant Store as ChatStore (SQLite)

    Host->>Runtime: process(prompt, chat_id="chat-1", mode=Mode.SAFE)
    Runtime->>Runtime: Acquire Per-Chat Turn Mutex
    Runtime->>Store: get_messages(chat_id)
    Store-->>Runtime: Session History
    Runtime->>Runtime: Compact Context & Assemble Prompt

    loop Autonomous Tool Rounds (Bounded <= max_tool_rounds)
        Runtime->>Registry: get_tools(mode=Mode.SAFE)
        Registry-->>Runtime: Filtered Tool Definitions
        Runtime->>Backend: chat(messages, tools)
        Backend-->>Runtime: Model Response (Text or Tool Calls)

        alt Model Emits Tool Calls (<= 16 tools)
            loop For Each Tool Call
                Runtime->>Policy: Validate Tool Call & Arguments
                alt Violation or Blocked
                    Policy-->>Runtime: Reject (Raise or Error Message)
                else Permitted
                    Runtime->>Registry: execute(tool_name, args, mode)
                    Registry->>Registry: Dispatch to Worker Thread (asyncio.to_thread)
                    Registry-->>Runtime: Tool Execution Result
                end
            end
            Runtime->>Runtime: Append Tool Calls & Results to Messages
        else Model Emits Final Text
            Runtime->>Runtime: Terminate Loop
        end
    end

    Runtime->>Store: append_message(chat_id, user_msg)
    Runtime->>Store: append_message(chat_id, assistant_msg)
    Store-->>Runtime: Committed
    Runtime->>Runtime: Release Per-Chat Turn Mutex
    Runtime-->>Host: Final Assistant Answer
```

---

<a id="sec-06"></a>
<a id="governance--runtime-invariants"></a>
## 6. Governance & Runtime Invariants

| # | Invariant | Description | Verification Method |
| :-: | :--- | :--- | :--- |
| **01** | **Backend Agnosticism & Zero Lock-in** | Standardized `ModelBackend` interface allows instantaneous swapping between Ollama, Anthropic, OpenAI, and CLI adapters. | `tests/test_backends.py` |
| **02** | **Dual-Mode Policy Isolation** | Strict isolation between Safe and Full execution modes. Safe mode permanently blocks shell writing and code mutation. | `tests/test_safety.py` |
| **03** | **Turn Serialization per Chat ID** | Asyncio mutex per `chat_id` prevents race conditions, conflicting turns, and interleaved state corruption. | `tests/test_runtime_regressions.py` |
| **04** | **Bounded Tool Execution & Anti-Runaway Protection** | Maximum 16 tools per single model response, bounded execution rounds, and configurable message history thresholds. | `tests/test_tool_loop.py` |
| **05** | **Non-Blocking Offloaded Tool Dispatch** | Synchronous tool callbacks run outside the main asyncio loop in a worker thread pool via `asyncio.to_thread`. | `tests/test_tool_provider.py` |
| **06** | **Fail-Closed Strict Mode Coercion** | `as_mode()` strictly resolves `"safe"` and `"full"`; unknown or ambiguous strings raise `ValueError` immediately. | `tests/test_safety.py` |
| **07** | **Hardened SSRF & Local Address Rejection** | `web_fetch` validates URL destinations and redirects against private IP subnets, loopback, and embedded userinfo. | `tests/test_tools_security.py` |
| **08** | **Concurrency-Safe SQLite WAL Storage** | `SQLiteChatStore` configures Write-Ahead Logging (WAL) and per-operation connection lifecycles to avoid lock contention. | `tests/test_session.py` |
| **09** | **Assistant Authority History Compaction** | Generated conversation summaries remain strictly at `assistant` role authority, preventing system prompt spoofing. | `tests/test_runtime_regressions.py` |
| **10** | **Cross-Platform Operating System Parity** | Allowlisted Windows executables resolve via trusted System32 directory; Linux and macOS resolve via standard POSIX paths. | `tests/test_tools_security.py` |
| **11** | **Pure Inference Queue Selection** | Deterministic FIFO selection with at most three consecutive foreground selections while background work waits; no process, resource, cancellation, or dispatch authority. | `tests/test_inference_queue_policy.py` |

---

<a id="sec-07"></a>
<a id="sibling-ecosystem-matrix"></a>
## 7. Sibling Ecosystem Matrix

`201miles-chat` operates as a central conversation runtime within the 201miles AI and open201miles autonomous ecosystem:

| Organization | Repository | Role & Architectural Synergy |
| :--- | :--- | :--- |
| `open201miles` | [system-gap-master](https://github.com/open201miles/system-gap-master) | Capability catalog, gap detection, and architectural synchronization. |
| `open201miles` | [bach](https://github.com/open201miles/bach) | Autonomous agent coordination and multi-agent execution kernel. |
| `open201miles` | [usmc](https://github.com/open201miles/usmc) | Unified swarm mission control and agent fleet orchestration. |
| `open201miles` | [clutch](https://github.com/open201miles/clutch) | Deterministic command dispatcher and agent capability connector. |
| `open201miles` | [connectors](https://github.com/open201miles/connectors) | Zero-dependency standard library inter-process communication bridge. |
| `open201miles` | [open-compute](https://github.com/open201miles/open-compute) | Computer vision and local desktop automation runtime. |
| `open201miles` | [convergence-reconciler](https://github.com/open201miles/convergence-reconciler) | Evidence-only reciprocal-transplant evaluator for software variants. |
| `open201miles` | [file-collect-sort-action](https://github.com/open201miles/file-collect-sort-action) | Deterministic file intake, categorization, and intake pipeline. |
| `dev-bricks` | [CareCenter-for-Codex](https://github.com/dev-bricks/CareCenter-for-Codex) | Background watchdog, database compaction, and developer health guardian. |
| `file-bricks` | [CloudLockFixer](https://github.com/file-bricks/CloudLockFixer) | Autonomous detection and remediation of cloud synchronization locks. |
| `file-bricks` | [ProSync](https://github.com/file-bricks/ProSync) | Resilient bi-directional file synchronization engine with conflict tracking. |
| `open201miles` | [clip-storyboard-director](https://github.com/open201miles/clip-storyboard-director) | Local-first AI storyboard director and video pipeline orchestrator. |
| `file-bricks` | [FolderHome](https://github.com/file-bricks/FolderHome) | High-performance desktop workspace navigator and local directory launchpad. |
| `open201miles` | [open-ocean](https://github.com/open201miles/201miles-adaptive-installer) | Comprehensive multi-repo test corpus and sovereign system integration bed. |
| `open201miles` | [decision-clicker](https://github.com/open201miles/decision-clicker) | Interactive decision logger and policy clicker for autonomous agent governance. |
| `dev-bricks` | [githubbot](https://github.com/dev-bricks/githubbot) | Autonomous multi-org GitHub management, repository health, and visibility bot. |
| `open201miles` | [.github](https://github.com/open201miles/.github) | Umbrella organization guidelines, community governance, and shared standards. |

---

<a id="sec-08"></a>
<a id="installation--requirements"></a>
## 8. Installation & Requirements

### System Requirements
- Python 3.11, 3.12, or 3.13
- Linux, macOS, or Windows

### Install via pip
```bash
# Install base package
pip install -e .

# Install with development and testing dependencies
pip install -e ".[dev]"

# Install with optional search and HTML extraction dependencies
pip install -e ".[search,html]"
```

---

<a id="sec-09"></a>
<a id="quickstart-guide"></a>
## 9. Quickstart Guide

```python
import asyncio
from miles201_chat import ChatRuntime, OllamaBackend, SQLiteChatStore

async def main():
    # 1. Initialize swappable local backend
    backend = OllamaBackend(default_model="qwen3.5:35b-a3b")

    # 2. Configure durable SQLite storage
    store = SQLiteChatStore()

    # 3. Create sovereign runtime
    runtime = ChatRuntime(
        backend=backend,
        store=store,
        system_prompt="You are an autonomous assistant operating in Sovereign Local-First mode.",
    )

    # 4. Process a turn securely
    response = await runtime.process(
        text="Summarize the current system status.",
        chat_id="user-session-01",
    )
    print("Assistant:", response)

if __name__ == "__main__":
    asyncio.run(main())
```

<a id="optional-loop-mode"></a>
### Optional loop mode and goal check (API 0.3.3)

Inside an async host, with an already configured `ModelBackend` instance named `backend`:

```python
runtime = ChatRuntime(backend, auto_continue=3, goal="Check every requested item")
result = await runtime.process_result("Work through the checklist", chat_id="loop-example")
print(result.answer, result.status)
```

- Defaults are `auto_continue=0` and `goal=""`. Without a positive budget, the first
  response without tool calls ends the turn; even a configured goal does not trigger a check.
- `auto_continue=N` permits at most N additional model calls after responses without
  tool calls. Ordinary responses receive `AUTO_NUDGE`. The first standalone completion
  response `FERTIG` (case insensitive, optionally followed by `.` or `!`) receives one
  `GOAL_CHECK` if a goal is set. Both prompts consume the same budget; a goal check
  requires remaining budget. Other text containing FERTIG does not count as completion.
- If the response after that check is incomplete, nudging resumes while budget remains.
  Another `FERTIG` ends the run without a second check. Without a goal, the first `FERTIG`
  ends it immediately. An unfinished run at the budget limit returns `RunStatus.AUTO_LIMIT`
  from `process_result`; `process` returns only the answer text.
- Tool calls have their separate `max_tool_rounds` ceiling: they do not consume the
  nudge budget or themselves trigger goal checking. Errors and tool limits can stop earlier.
  Backends with `manages_own_tools=True` bypass this runtime loop and are called once.
- `auto_used` and `goal_checked` reset for every invocation and are not persisted.
  Different `chat_id` values can run concurrently; turns for the same ID are serialized.
  This library API adds no CLI, ticker or persistent background job. A model's completion
  marker is not independent evidence that the goal was met.

The package, runtime, module manifests and SKILL share the frozen version 0.3.3;
SECURITY supports its 0.3.x line. Changes remain under Unreleased, without release authorization.

### Ollama keep-alive and host lock awareness

The static `keep_alive` value remains available. Hosts that need a current
lock- or capacity-aware decision can inject a synchronous, parameterless
`keep_alive_resolver`:

```python
from miles201_chat import OllamaBackend, create_backend

def keep_alive_resolver() -> str | int | None:
    return "10m" if host_allows_model_residency() else None

backend = OllamaBackend(
    keep_alive="10m",
    keep_alive_resolver=keep_alive_resolver,
)

# The factory accepts the same host-only seam:
backend = create_backend(
    {"type": "ollama", "keep_alive": "10m"},
    keep_alive_resolver=keep_alive_resolver,
)
```

The resolver runs once per Ollama chat request. Its return value replaces the
static value; `None`, invalid values, or resolver exceptions omit the
`keep_alive` field (fail-closed). Without a resolver, the existing static
behavior is unchanged. The host owns all lock and capacity state.

---

<a id="sec-10"></a>
<a id="plugin-tools--provider-protocol"></a>
## 10. Plugin Tools & Provider Protocol

Define custom tools and attach them to the runtime using the extensible `ToolRegistry`:

```python
from miles201_chat import Mode, ToolRegistry, tool_def

def weather_handler(name: str, args: dict, mode: Mode, policy) -> str:
    location = args.get("location", "Berlin")
    return f"Weather in {location}: 21°C, Sunny."

registry = ToolRegistry()
registry.register(
    definition=tool_def(
        name="get_weather",
        description="Fetch current weather conditions for a specified city.",
        properties={"location": {"type": "string", "description": "City name"}},
        required=["location"],
    ),
    handler=weather_handler,
    modes={Mode.SAFE, Mode.FULL},
)
```

Host applications with bespoke dispatch infrastructure can implement the `ToolProvider` protocol (`get_tools(mode)` and `execute(name, args, mode)`) directly without instantiating `ToolRegistry`.

For audit-friendly excerpts, a host may opt into `miles201_chat.read_evidence.format_read_evidence`. It returns a JSON string under the versioned `201miles.read-evidence.v1` schema with actual line numbers, per-line character offsets, explicit EOF/truncation state, and a continuation cursor. Offsets count Unicode code points in line content and exclude line terminators. A trailing CR in a non-EOF chunk remains pending until the next chunk or confirmed EOF resolves whether it is CRLF or a standalone CR line ending. A source SHA-256 is included only when the reader certifies a complete file read and the returned projection is not cut. This helper only formats metadata supplied by the host: it performs no file or path access and grants no read authority. Existing readers and their legacy text output are unchanged.

```python
from miles201_chat.read_evidence import format_read_evidence

# Format bounded, source-located text excerpt with continuation cursor
evidence_json = format_read_evidence(
    text="print('Hello, Sovereign World!')\n",
    start_line=1,
    source_eof=True,
    source_complete=True,
    source_sha256="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
)
```

---

<a id="sec-11"></a>
<a id="storage--persistence"></a>
## 11. Storage & Persistence

`201miles-chat` decouples storage completely via the `ChatStore` protocol:
- **`InMemoryChatStore`:** Ephemeral in-memory store suitable for testing, stateless microservices, and one-off CLI sessions.
- **`SQLiteChatStore`:** Durable on-disk SQLite store with Write-Ahead Logging (WAL) enabled, connection pooling per operation, and automated transaction rollback on errors.

```python
from miles201_chat import SQLiteChatStore

# Opens ~/.201miles/chat.db by default or custom path
store = SQLiteChatStore(db_path="/path/to/custom_chat.db")
```

---

For opt-in unattended runs, structured outcomes and task planning with existing store adapters, see [Planning and run outcomes](docs/PLANNING.md).

---

<a id="sec-12"></a>
<a id="security-policy--trust-model"></a>
## 12. Security Policy & Trust Model

`201miles-chat` is engineered from the ground up for high-assurance local execution:
- Unprivileged user-mode execution;
- Strict SSRF blocking on external HTTP requests;
- Sandboxed CLI backends preventing unauthorized write actions;
- For our vulnerability disclosure program, 48-hour SLA, and security contacts, see [SECURITY.md](SECURITY.md).

---

<a id="sec-13"></a>
<a id="verification--ci-testing"></a>
## 13. Verification & CI Testing

Run the full automated test suite, including metadata contract tests and linting:

```powershell
# Set UTF-8 encoding in PowerShell
$env:PYTHONIOENCODING="utf-8"

# Run complete pytest test suite
pytest

# Verify code styling and formatting
ruff check .

# Validate package build distribution
python -m build --sdist --wheel
```

---

<a id="sec-14"></a>
<a id="changelog--provenance"></a>
## 14. Changelog & Provenance

- **Provenance:** Decoupled and refined from BACH `hub/_services/chat/chat_runtime.py` and `hub/_services/llm/model_backend.py`. All monolithic database and server bindings removed.
- **License:** Licensed under the permissive [MIT License](LICENSE).
- **Changelog:** Detailed version history and architectural milestones are maintained in [CHANGELOG.md](CHANGELOG.md).

---

<a id="sec-15"></a>
<a id="target-personas--discoverability"></a>
## 15. Target Personas & Discoverability

`201miles-chat` addresses distinct architectural requirements across sovereign and agentic domains:

### Target Personas & Audience Profiles
- **[PERSONA-01] Sovereign Agent Developers:** Require bounded tool execution, hard limits on recursive tool loops (max 16 calls), and turn serialization per session without runaway loop risks.
- **[PERSONA-02] Desktop & System Tray Application Authors:** Require an embeddable, async-native conversation engine that offloads blocking operations without requiring background server daemons.
- **[PERSONA-03] Privacy-First Enterprise Architects:** Require air-gapped or zero-egress compliance where external network requests are strictly forbidden and SSRF boundaries are mathematically verified.
- **[PERSONA-04] Local LLM & Ollama Power Users:** Require native, low-latency communication with Ollama, LM Studio, and Hermes backends with automatic model detection and fallback handling.

### High-Intent Search Queries
- `"backend-agnostic chat runtime python"`
- `"local-first agent chat engine ollama"`
- `"safe vs full execution mode python llm"`
- `"anti-ssrf tool calling python"`
- `"async chat session serialization sqlite wal"`
- `"embeddable python chat engine no fastapi"`
- `"bounded tool loop runaway guardrails"`
- `"hermes agent xml tool calling python"`
- `"lmstudio python backend adapter auto detection"`

---

<a id="sec-16"></a>
<a id="third-party-licenses--transparency"></a>
## 16. Third-Party Licenses & Transparency

`201miles-chat` maintains a minimal dependency footprint to preserve embeddability and eliminate supply chain attack surfaces:
- **Core Runtime Dependency:** `httpx` (BSD-3-Clause) - pure HTTP transport.
- **Optional Extensions:** `duckduckgo-search` (MIT) and `lxml` (BSD-3-Clause / ZPL 2.1).
- **Build & Quality Tooling:** `setuptools` (MIT), `pytest` (MIT), `pytest-asyncio` (Apache-2.0), `ruff` (MIT / Apache-2.0).
- **Canonical Attribution Notice:** Canonical project attribution and open-source relationships are documented in [NOTICE](NOTICE).
- **Level 1 SBOM Plain-Text Companion:** Full dependency inventory, permissive license breakdown, and compliance guarantees are recorded in [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
- **Runtime Governance Invariants:** Governed by `INV-LOCAL-01` (100% Local-First & Zero-Egress), `INV-UNPRIV-02` (Unprivileged RunAsInvoker), and `INV-LOOPBACK-03` (Loopback-Only IPC).
- Full legal texts, dependency mappings, and governance guarantees are audited in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) and [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).

---

<a id="sec-17"></a>
<a id="statutory-disclaimer--security-response-sla"></a>
## 17. Statutory Disclaimer & Security Response SLA

### Statutory Open-Source Disclaimer (§ 521 BGB)

Die Bereitstellung dieser Software erfolgt als unentgeltliche Open-Source-Leistung gemäß deutschem Recht (§ 521 BGB - Gefälligkeitsrecht / unentgeltliche Zuwendung). Die Haftung ist auf Vorsatz und grobe Fahrlässigkeit beschränkt. Es wird keine Gewähr für Mängelfreiheit oder unterbrechungsfreie Funktionsfähigkeit übernommen.

This software is provided free of charge under the MIT License and governed by German statutory law (§ 521 BGB). Liability is limited to intent and gross negligence. No warranty is provided for defect-free operation or continuous fitness for purpose.

### Binding 48-Hour Security Response SLA

We treat all security vulnerabilities, sandbox escapes, SSRF attempts, and tool runaway risks with the highest priority:
- **Initial Acknowledgment:** Within **48 hours** of receiving your report.
- **Triage & Status Assessment:** Within **5 business days** with an initial risk assessment and remediation plan.
- **Coordinated Disclosure:** Coordinated patches are validated locally across operating systems and published via GitHub Advisories.
- **Reporting Channels:** Submit private advisories via [GitHub Security Advisories](https://github.com/open201miles/201miles-chat/security/advisories/new) or contact `lukisch@users.noreply.github.com`. For full details, see [SECURITY.md](SECURITY.md).

---

<a id="sec-18"></a>
<a id="competitive-differentiation-matrix--alternatives"></a>
## 18. Competitive Differentiation Matrix & Alternatives

`201miles-chat` is engineered for developers seeking sovereign, deterministic, and safe local-first chat runtimes rather than monolithic, cloud-dependent agent frameworks:

| Evaluation Dimension | 201miles-chat (open201miles) | LangChain Agents | LlamaIndex | Microsoft AutoGen | Direct Vendor SDKs |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Local-First & Zero-Egress** | **Primary Architecture (INV-01)** | Cloud-First / Telemetry | Cloud-First / Observability | Cloud/Enterprise | Cloud API Only |
| **Dual-Mode Security (Safe/Full)** | **Built-In (Fail-Closed INV-05/09)** | Add-on Middleware | None (Host Permissions) | Docker/Sandbox Only | None |
| **Strict Tool Loop Round Ceilings**| **Enforced Cap (Max 16 tools INV-07)** | Configurable Soft Cap | Configurable Loop | Prone to Runaway Loops | Manual Implementation |
| **Anti-SSRF & Private IP Filter**  | **Native RFC-1918 & Loopback Block** | None (User Responsibility) | None | None | None |
| **Session Turn Serialization**     | **Asyncio Mutex per chat_id (INV-06)**| None (Race Conditions) | None | Asyncio Actor Pattern | Manual Implementation |
| **Minimal Core Dependencies**      | **httpx only (1 external dep)** | 100+ transitive packages | 50+ transitive packages | 30+ packages | Minimal (SDK only) |
| **Server-Free In-Process Embedding**| **Pure Library (Zero FastAPI)** | Server/Orchestrator | Server/Orchestrator | Multi-Agent Runner | Embeddable |
| **Native Multi-Backend Support**   | **Ollama, LM Studio, Hermes, CLI** | Broad Ecosystem | RAG Focused | OpenAI Focused | Single Vendor |
| **SQLite WAL Persistence**         | **Pluggable ChatStore Protocol** | External Connectors | External Vector DBs | In-Memory / CosmosDB | None |
| **Verifiable Invariants (INV 1-10)**| **100% Contract-Tested** | None | None | None | None |
