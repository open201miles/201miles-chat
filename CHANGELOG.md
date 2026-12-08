# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed
- Replaced exact-major substring pins in `tests/test_metadata.py` workflow contract assertions with numeric minimum-major guards (`checkout >= v4`, `setup-python >= v5`, `stale >= v9`, `first-interaction >= v3`, `github-script >= v7`, `EndBug/label-sync >= v2`), unblocking Dependabot GitHub Actions major updates while still failing closed on downgrades or unpinned refs.
- Aligned the stale SKILL API version with the frozen package/runtime/module version 0.3.3 (not an independently versioned skill); extended metadata parity coverage to SKILL and both SECURITY support tables (`0.3.x`). No tag or publication is implied.
- Documented the existing loop/goal API, shared nudge/check budget, per-invocation state, and structured stop outcomes in English/German READMEs and SKILL; corrected the Quickstart call to the actual `process(text, chat_id)` signature.
- Added deterministic parallel-session and post-goal-check regression coverage (including exhausted budgets and invocation resets) plus the optional keyword-only async `tool_dispatcher` seam on `ChatRuntime` preserving the default `asyncio.to_thread` execution path.

### Added
- **Discoverability, Test Badge Alignment & Read Evidence Documentation (Pfad B — 2026-11-01):**
  - Synchronized Shields.io test suite and verification badges across `README.md` and `README_de.md` to `tests-198 passed | 100% green` and `last checked-2026--11--01` / `geprüft-2026--11--01`, reflecting the full 198 passing tests baseline.
  - Enhanced Section 4 System Architecture Flowchart with `EVIDENCE` node for the `format_read_evidence` projection under schema `201miles.read-evidence.v1`.
  - Added runnable Python usage snippets in Section 10 across English and German editions demonstrating bounded excerpt formatting, cursor tracking, and SHA-256 verification.
  - Re-audited Level 1 SBOM text companion `THIRD_PARTY_LICENSES.txt` and `THIRD_PARTY_LICENSES.md` Stand 2026-11-01 across all 10 governance and runtime invariants (`INV-LOCAL-01` .. `INV-SLA-10`), confirming unprivileged `RunAsInvoker` non-elevation (`INV-UNPRIV-02`) and 100% zero-copyleft permissive stack.
  - Synchronized `llms.txt` context index Stand 2026-11-01 with 198 verified tests baseline and `miles201_chat.read_evidence` module specification.
  - Strict version freeze discipline: version `0.3.3` preserved unchanged.
  - Extended automated contract tests in `tests/test_metadata.py` with 2026-11-01 recency, badge test counts (198 passed), read evidence documentation parity, and Level 1 SBOM audit currency.
- **CI Matrix Hardening, Dependabot Provisioning, Lock Defense & Contract Test Expansion (Pfad A — 2026-11-02):**
  - Provisioned `.github/dependabot.yml` for weekly automated GitHub Actions and pip dependency updates, setting `open-pull-requests-limit: 0` to disable pip version-update PRs while preserving separately limited security-update PRs.
  - Hardened `.github/workflows/ci.yml` with `workflow_dispatch` manual trigger support, event-bound committed whitespace gate (`python scripts/check_committed_whitespace.py`), multi-OS matrix (Ubuntu, Windows, macOS), and Python 3.11-3.13 matrix coverage.
  - Reinforced `.gitignore` with comprehensive canonical lock shields (`LOCK.team.*`, `LOCK.community.*`, `LOCK.task.*`, `LOCK-CACHE*`) and agent workspace artifacts (`.gemini/`, `.antigravity/`, `.cursor/`).
  - Implemented dedicated hermetic contract test suite `tests/test_contracts.py` verifying root canonical manifests, CI matrix controls, Dependabot ecosystem configurations, lock shielding, and PEP 639 licensing compliance.
  - Strict version freeze discipline: version `0.3.3` preserved unchanged.
- **Opt-in source-located read evidence:** Added the pure `miles201_chat.read_evidence.format_read_evidence` projection with versioned JSON, actual line numbers, character offsets, explicit truncation/EOF state, a continuation cursor, a deferred ambiguous terminal CR until the reader confirms more input or EOF, and a hash gated on a complete uncut source. No reader, authorization, or legacy output behavior changes.
- **Discoverability, Topic Saturation & Level 1 SBOM Currency (Pfad B — 2026-10-08):**
  - Saturated exact 20/20 topics on GitHub repository via `gh api` (`agent-orchestration`, `ai-agents`, `anthropic`, `anti-ssrf`, `asyncio`, `backend-agnostic`, `chat`, `chat-runtime`, `claude`, `cli`, `dual-mode`, `201miles`, `llm`, `local-first`, `ollama`, `open201miles`, `openai`, `python`, `safe-mode`, `zero-egress`).
  - Configured canonical repository homepage URL `https://github.com/open201miles/201miles-chat#readme` and updated repository description via `gh repo edit`.
  - Re-audited Level 1 SBOM text companion `THIRD_PARTY_LICENSES.txt` and `THIRD_PARTY_LICENSES.md` Stand 2026-10-08, re-verifying all 10 governance and runtime invariants (`INV-LOCAL-01` .. `INV-SLA-10`), unprivileged `RunAsInvoker` non-elevation (`INV-UNPRIV-02`), and 100% zero-copyleft permissive stack.
  - Synchronized Shields.io test suite and verification badges across `README.md` and `README_de.md` (`tests-180 passed | 100% green`, `last checked-2026--10--08` / `geprüft-2026--10--08`).
  - Synchronized `llms.txt` context index Stand 2026-10-08 with 180 verified test baseline and Level 1 SBOM companion links.
  - Documented Pfad B deliverables and actionable discovery recommendations in `README.md`.
  - Strict version freeze discipline: version `0.3.3` preserved unchanged.
  - Extended automated contract tests in `tests/test_metadata.py` with 2026-10-08 recency, badge test counts, Level 1 SBOM audit currency, and marketing log verification.
- **Release Readiness & Final Gate Check Hardening (AI Modules Care 2026-10-03):**
  - Achieved 10/10 PASS on `final_gate_check.py` (`*** READY FOR PUBLIC RELEASE ***`).
  - Added explicit `*.pyc`, `.env`, `.env.*`, and `data/` patterns to `.gitignore` (Gate 1).
  - Sanitized backend test fixtures in `tests/test_backends.py` to prevent secret scanner false positives (Gate 6).
  - Upgraded `TODO.md` with standardized `## STATUS` table covering all 10 release gates, invariants, audit metadata, and gate readiness (Gate 10).
  - Added PEP 561 marker `src/miles201_chat/py.typed` and registered `[tool.setuptools.package-data]` in `pyproject.toml`.
  - Standardized `201miles-chat` package metadata as active.
  - Extended contract tests in `tests/test_metadata.py` with PEP 561, TODO status table, manifest schema compliance, and automated release gate verification.
- **CI/CD Lifecycle Workflows Provisioning & Hardening (Pfad A):**
  - Added `.github/workflows/auto-assign.yml` using `actions/github-script@v7`, `timeout-minutes: 5`, least-privilege `pull-requests: write`, and concurrency protection `cancel-in-progress: true`.
  - Added `.github/workflows/label-sync.yml` using `EndBug/label-sync@v2`, `timeout-minutes: 5`, least-privilege `issues: write`, and concurrency protection `cancel-in-progress: true`.
  - Added canonical `.github/labels.yml` with 11 standard labels compliant with GOVERNANCE.md §4.2.
  - Added bilingual `CONTRIBUTING.md` documenting foundational governance invariants (`INV-LOCAL-01` .. `INV-SLA-10`), unprivileged `RunAsInvoker` non-elevation, Plan D local repository clone conventions, and pre-commit quality gates.
- **Multi-Host Sync & Canonical Lock Defense (.gitignore):**
  - Expanded `.gitignore` with cloud-sync conflict patterns, canonical lock guards (`LOCK.dev.*`), and editor/OS metadata (`ehthumbs.db`, `Desktop.ini`, `*.swo`, `TASKPLAN_*.md`).
- **PEP 621 Metadata Packaging Standard:**
  - Registered `Contributing`, `Plain-Text License`, and `Level 1 SBOM` URLs in `pyproject.toml` under `[project.urls]`.
  - Hardened pytest `norecursedirs` with `.hypothesis`, `.turbo`, `.nyc_output`, and `.tox`.
- **Level 1 SBOM Re-Audit & Recency Stand 2026-10-01:**
  - Audited and updated `THIRD_PARTY_LICENSES.md` and plain-text companion `THIRD_PARTY_LICENSES.txt` Stand 2026-10-01, verifying unprivileged `RunAsInvoker` execution and 100% zero-copyleft permissive stack.
- **18-Point Bilingual Navigation & Dual Anchors (Pfad B):** Expanded quick navigation to 18 points across `README.md` and `README_de.md` with reciprocal dual HTML anchors (`<a id="sec-01"></a>` .. `<a id="sec-18"></a>`) ensuring seamless navigation and cross-linking.
- **ASCII Architectural Topology Projection (Section 4):** Integrated a Four-View Architectural Topology diagram into Section 4 across both language editions, projecting Host Application Runtimes, ChatRuntime Core Engine, Dual-Mode Security Perimeter, and Universal Model Backends.
- **10-Dimension Competitive Differentiation Matrix (Section 18):** Formulated a comprehensive comparison matrix evaluating `201miles-chat` against LangChain Agents, LlamaIndex, Microsoft AutoGen, and Direct Vendor SDKs across local-first isolation, dual-mode security, tool ceilings, anti-SSRF, turn serialization, and dependencies.
- **Statutory Disclaimer & 48h Security SLA (Section 17):** Added German Civil Code (§ 521 BGB Gefälligkeitsrecht) disclaimer and binding 48-hour Security Response SLA in `README.md` and `README_de.md`.
- **Level 1 SBOM Plain-Text Companion & Canonical Notice:** Deployed canonical root `NOTICE` attribution file and Level 1 SBOM `THIRD_PARTY_LICENSES.txt` with full dependency inventory, unprivileged RunAsInvoker non-elevation certification, zero-copyleft guarantee, and complete invariant mapping table (`INV-LOCAL-01` .. `INV-SLA-10`).
- **PEP 621 Topic Saturation & Metadata Packaging:** Saturated 20 keywords in `pyproject.toml`, registered `Notice` and `Third-Party Licenses (Text)` in `[project.urls]`, configured `license-files` whitelist with `NOTICE` and `THIRD_PARTY_LICENSES.txt`, and hardened pytest configuration with `--basetemp=.pytest_temp`.
- **Contract Test Suite Expansion:** Extended `tests/test_metadata.py` with contract tests verifying 18-point quick navigation, dual reciprocal HTML anchors, ASCII topology projection, comparative matrix, statutory disclaimer, Level 1 SBOM text companion, and NOTICE file integrity.

## [0.3.3] - 2026-09-20

### Added
- **Planning Mode & TaskStore Protocol (PR #2):**
  - Added `plan(runtime, brief, store, category=...)` allowing a model to decompose broad specifications into scoped work packages with explicit prerequisites.
  - Added `TaskStore` protocol for modular task backend integration and `SQLiteTaskStore` as a batteries-included local SQLite implementation.
  - Added `docs/PLANNING.md` detailing planning mechanics, receipt isolation, and integration recipes.
- **Opt-in Loop Mode & Goal Check (PR #2):**
  - Added `auto_continue=N` for autonomous multi-step execution.
  - Added `goal=...` verification check run exactly once when completion is claimed.
- **Structured Run Outcomes & Robustness Fixes (PR #2 / T-20260906-157208586):**
  - Added `RunResult`, `RunStatus`, and `ChatRuntime.process_result()`.
  - Resolved review findings F1-F7: standalone completion markers (`_is_done`), preserved assistant intermediate history across nudges, `ContextVar` invocation-scoped task receipt tracking, adaptive canonical ID readback without arbitrary snapshot caps, uncapped `ready()` dependency evaluation, cross-category completed dependency resolution, and strict separation between package quality (`packages_ok`) and backend execution status (`run.ok`).
- **GitHub Actions Lifecycle Automation:** Deployed `.github/workflows/stale.yml` (automated daily triage with `actions/stale@v9`, 10-minute timeout) and `.github/workflows/welcome.yml` (contributor first interaction with `actions/first-interaction@v3`, 5-minute timeout).
- **Automated Contract Tests:** Expanded `tests/test_metadata.py` with contract tests verifying CI permissions, timeouts, lifecycle workflows, `.gitignore` canonical lock & multi-host sync defense patterns, PEP 621 license files and testrunner configuration.

### Changed
- **Technical Hygiene & CI Guardrails (Pfad A):**
  - Enforced least-privilege `permissions: contents: read` and `timeout-minutes: 15` on CI test matrix job (`.github/workflows/ci.yml`).
  - Hardened `.gitignore` with canonical lock defense (`LOCK.user.*`, `LOCK.until.*`, `LOCK.condition.*`, `.automation-lock`, `!package-lock.json`) and cloud-sync conflict patterns (`*conflicted copy*`).
  - Standardized PEP 621 packaging in `pyproject.toml` with `license-files = ["LICENSE", "THIRD_PARTY_LICENSES.md"]` and hardened pytest configuration (`minversion = "7.0"`, `norecursedirs`).
  - Re-audited `THIRD_PARTY_LICENSES.md` for release 0.3.3 with unprivileged RunAsInvoker non-elevation certification and zero-copyleft guarantees.
  - Harmonized version 0.3.3 across manifests (`pyproject.toml`, `src/miles201_chat/__init__.py`, `README.md`, `README_de.md`, and `llms.txt`).

## [0.3.2] - 2026-09-12

### Added
- **Third-Party Licenses & Software Inventory:** Created audited [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) documenting core runtime dependencies (`httpx>=0.27`), optional dependencies (`duckduckgo-search>=6.0`, `lxml>=5.0`), build tooling (`setuptools`, `build`, `pytest`, `pytest-asyncio`, `ruff`), PSF stdlib coverage, and 10 verifiable runtime governance invariants (`INV-LOCAL-01` to `INV-SLA-10`).
- **Target Personas & Audience Profiles:** Documented 4 distinct target personas (Sovereign Agent Developers, Desktop & System Tray Application Authors, Privacy-First Enterprise Architects, Local LLM & Ollama Power Users) with explicit pain points and architectural solutions in bilingual documentation and `README.md`.
- **High-Intent Search Queries & SEO Matrix:** Integrated bilingual keyword clusters across English and German documentation and metadata for sovereign discovery.
- **5-Way Competitive Differentiation Matrix:** Formulated 10-dimension comparison matrix contrasting `201miles-chat` against LangChain Agents, LlamaIndex, Microsoft AutoGen, and raw vendor SDKs.
- **Extended Sibling Ecosystem Integration:** Expanded cross-linked ecosystem table to 17 sovereign repositories across `open201miles`, `dev-bricks`, `file-bricks`, and `open201miles`.
- **Contract Test Suite Expansion:** Added automated test assertions in `tests/test_metadata.py` verifying version parity 0.3.2, 16 quick navigation points, target personas, third-party licenses contract, and PEP 621 extended project URLs.

### Changed
- **Documentation & Navigation Modernization (Pfad B):** Expanded bilingual quick navigation from 14 to 16 points in `README.md` and `README_de.md` with dedicated anchors `#target-personas--discoverability` / `#zielgruppen--auffindbarkeit` and `#third-party-licenses--transparency` / `#drittanbieter-lizenzen--transparenz`.
- **Shields.io Badges Enhancement:** Added Third-Party Licenses audited badge and Last Checked badge.
- **PEP 621 Project URLs:** Registered `"Third-Party Licenses"` and `"LLM-Ready"` endpoints in `pyproject.toml`.
- **Version Harmonization:** Synchronized release version 0.3.2 across `src/miles201_chat/__init__.py`, `pyproject.toml`, `README.md`, `README_de.md`, and `llms.txt`.

## [0.3.1] - 2026-09-11

### Changed
- **Technical Hygiene & Packaging Hardening (Pfad A):**
  - Enhanced `.gitignore` with multi-host cloud synchronization conflict patterns (`* (kopie)*`, `* (copy)*`), multi-agent locks (`LOCK`, `LOCK.permissions.json`, `uv.lock`), and coverage artifacts (`.coverage.*`, `coverage/`).
  - Standardized multi-OS CI workflow step (`.github/workflows/ci.yml`) with explicit `pytest -ra -v` flags.
  - Registered `Marketing Log` in `pyproject.toml` `[project.urls]`.
  - Appended Pfad A hygiene milestone entry to `README.md`.
  - Expanded metadata and contract test suite in `tests/test_metadata.py` with 4 new contract tests (`test_marketing_log_contract`, `test_gitignore_extended_hygiene`, `test_changelog_recent_pfad_a_entry`, `test_pytest_configuration_and_flags`).
  - Synchronized version 0.3.1 across `pyproject.toml`, `src/miles201_chat/__init__.py`, `README.md`, `README_de.md`, and `llms.txt`.

## [0.3.0] - 2026-09-10

### Added
- **LMStudioBackend:** Native backend adapter for LM Studio with automated loaded model detection, availability probing, and fast non-blocking socket checks.
- **HermesBackend:** Dedicated backend adapter for Hermes Agent integration with XML tool-call fallback parsing, thought handling, and OpenRouter header support.
- **MCPToolProvider:** Standards-compliant MCP (Model Context Protocol) tool integration into `ToolRegistry` and `ToolProvider` seams.
- **Bytecode Compilation Gate:** Automated `python -m compileall` bytecode verification step added to the multi-OS CI workflow matrix.

### Changed
- **Technical Hygiene & Packaging Hardening (Pfad A):**
  - Hardened `.gitignore` with comprehensive multi-host conflict patterns, test/lint caches (`.ruff_cache/`, `.mypy_cache/`, `.pytest_cache/`), canonical lock formats, and temporary files.
  - Standardized `pyproject.toml` with `addopts = "-ra -v"` for pytest execution.
  - Replaced inline lambda expression with explicit function definition in `MCPToolProvider.register_into` to satisfy Ruff E731.
  - Updated bilingual `SECURITY.md` supported versions matrix for `0.3.x`.
  - Refreshed documentation badges and contract test suite across bilingual READMEs and `llms.txt`.

## [0.2.0] - 2026-09-08

### Added
- **Visual Architecture & Bilingual Documentation:** English (`README.md`) and German (`README_de.md`) landing pages with 14 quick navigation anchors and dual Mermaid diagrams (`flowchart TD` system architecture and `sequenceDiagram` lifecycle).
- **Governance & Runtime Invariants Matrix:** 10 core system invariants detailing backend agnosticism, turn serialization, anti-runaway loop bounding, fail-closed coercion, anti-SSRF protections, and cross-platform command resolution.
- **Sibling Ecosystem Matrix:** 12 cross-linked partner repositories across `open201miles`, `dev-bricks`, `file-bricks`, and `open201miles`.
- **Machine-Readable LLM Specification:** `llms.txt` architectural index for autonomous agents and code intelligence tools.
- **Bilingual Security Policy:** Enhanced `SECURITY.md` establishing 48-hour response SLA, 5-day triage commitment, private GitHub security advisories, and trust model invariants.
- **Continuous Integration Workflow:** GitHub Actions multi-OS matrix (`.github/workflows/ci.yml`) testing Ubuntu, Windows, and macOS on Python 3.11, 3.12, and 3.13 with Ruff linting and pytest.
- **Metadata Contract Test Suite:** Automated contract tests (`tests/test_metadata.py`) verifying documentation parity, badges, invariants, and packaging metadata.
- **PEP 621 Standard Packaging:** Enriched `pyproject.toml` with keywords, classifiers, project URLs, and test dependency group.

### Changed
- Named the tool seam: `ToolProvider` is the protocol `ChatRuntime` requires from whatever supplies its tools, `ToolRegistry` remains the batteries-included implementation, and an application may inject its own object instead.
- Made `Mode` a `StrEnum`, so `str()` and f-strings render `"safe"` instead of `"Mode.SAFE"` — host applications print the mode into chat replies.
- Accepted the plain strings `"safe"`/`"full"` wherever a `Mode` is expected (`as_mode`, fail-closed: an unknown value raises instead of falling back).
- Configured the pytest `src` path so the documented test command works from a clean project checkout without a prior editable installation.
- Resolved allowlisted Windows system commands from the trusted System32 directory even when Git for Windows shadows the command earlier on `PATH`.

## [0.1.2] - 2026-07-23

- OllamaBackend: neuer Parameter `keep_alive` (Konstruktor + `create_backend`-Config + chat-Payload) — BACH-Nachzug vom 12.07. (Modell nach Antwort im Speicher halten).
- Default-Modell auf `qwen3.6:35b-mlx` gehoben (3 Stellen) — konsistent mit dem systemweiten Modellwechsel.
- Delta-Check gegen BACH (2026-07-23): architektonisch deckungsgleich, Safety voraus; Compute-Lock-Verhandlung bewusst nicht extrahiert. Vorbestehender test_safety-Fail als TODO-Bug erfasst.

## [0.1.1] - 2026-07-15

- made built-in file readers shell-free and cross-platform;
- narrowed Safe mode command execution and added public-destination validation and response limits for web fetching;
- bound custom policies correctly and honored explicitly empty mode sets;
- serialized turns per chat and made SQLite access safe for concurrent callers;
- bounded tool calls, input, context and in-memory session growth;
- kept model-generated history summaries at assistant rather than system authority;
- fixed backend timeout, HTTP error and Anthropic tool-correlation handling;
- made CLI execution stateless, bounded and compatible with current Codex flags;
- added package metadata, MIT license, release/security documentation and regression coverage.

## [0.1.0] - 2026-07-03

- extracted the backend-agnostic runtime from BACH;
- added injectable stores, tools and model backends;
- added initial safety and tool-loop tests.
