# Contributing to 201miles-chat

[English](#english) | [Deutsch](#deutsch)

---

<a id="english"></a>
## English

Thank you for your interest in contributing to **201miles-chat**!

### Architectural Principles & Governance Invariants

`201miles-chat` is a sovereign, backend-agnostic Python chat runtime engineered for local-first agent systems. It adheres to strict zero-egress, local-first runtime principles and decoupled execution. All contributions must respect our foundational invariants:

1. **100% Local-First & Zero-Egress (`INV-LOCAL-01`)**: Core orchestration requires zero external network calls; local models (Ollama, LM Studio) execute entirely on-device without telemetry.
2. **Unprivileged RunAsInvoker (`INV-UNPRIV-02`)**: The software runs strictly in user-mode with standard OS privileges; administrative/root rights or UAC elevation are never requested.
3. **Loopback-Only IPC (`INV-LOOPBACK-03`)**: Local model backend communication is bound to `127.0.0.1` and `localhost` by default.
4. **Anti-SSRF Protection (`INV-SSRF-04`)**: Outbound HTTP tools block private RFC-1918 subnets, link-local addresses, cloud metadata endpoints, and embedded credentials in URLs.
5. **Dual-Mode Security Perimeter (`INV-POLICY-05`)**: Hard separation between Safe Mode (read-only allowlists) and Full Mode (explicit opt-in).
6. **Per-Chat Turn Serialization (`INV-ISOLATION-06`)**: Per-chat asyncio mutex guarantees strictly serialized execution turns per `chat_id`.
7. **Bounded Tool Loop Ceilings (`INV-BOUNDED-07`)**: Enforced ceilings on max tool calls and autonomous loop rounds prevent runaway execution.
8. **Offloaded Synchronous Dispatch (`INV-OFFLOAD-08`)**: Synchronous tool handlers execute in worker threads via `asyncio.to_thread`.
9. **Fail-Closed Mode Coercion (`INV-FAILCLOSED-09`)**: All mode arguments undergo strict validation via `as_mode()`; unknown strings raise `ValueError`.
10. **48h Security Response Target (`INV-SLA-10`)**: Aim to respond to and triage vulnerability reports, with a first response within 48 hours, via [SECURITY.md](SECURITY.md).

### Development Guidelines & Quality Gates

- **Local Development**: Clone the repository locally and run tests inside an isolated Python environment.
- **Python Compatibility**: Python 3.11, 3.12, and 3.13 support.
- **Version Freeze Policy**: Versions are strictly frozen unless explicitly authorized by maintainers. All ongoing improvements land under `## [Unreleased]` in `CHANGELOG.md`.
- **Pre-commit Quality Gates**:
  - Bytecode compilation: `python -m compileall -q src tests`
  - Code formatting & linting: `ruff check .`
  - Automated test suite: `pytest -ra -v` (100% green required)
- **Security Vulnerabilities**: Never report security vulnerabilities publicly. Please follow our [SECURITY.md](SECURITY.md) guidelines for responsible disclosure (48h response target).

---

<a id="deutsch"></a>
## Deutsch

Vielen Dank für Ihr Interesse an einer Mitarbeit an **201miles-chat**!

### Architektur-Prinzipien & Governance-Invarianten

`201miles-chat` ist eine souveräne, backend-agnostische Python-Chat-Runtime für lokale Agenten-Systeme. Sie unterliegt strikten Local-First- und Zero-Egress-Prinzipien. Alle Beiträge müssen unsere grundlegenden Invarianten einhalten:

1. **100% Local-First & Zero-Egress (`INV-LOCAL-01`)**: Die Kern-Orchestrierung erfordert keine externen Netzaufrufe; lokale Modelle (Ollama, LM Studio) laufen vollständig on-device ohne Telemetrie.
2. **Unprivilegierter RunAsInvoker (`INV-UNPRIV-02`)**: Die Software läuft rein im Standard-Benutzerkontext; administrative Rechte oder UAC-Elevation werden niemals angefordert.
3. **Loopback-Only IPC (`INV-LOOPBACK-03`)**: Lokale Modell-Kommunikation ist standardmäßig an `127.0.0.1` und `localhost` gebunden.
4. **Anti-SSRF-Schutz (`INV-SSRF-04`)**: Ausgehende HTTP-Tools blockieren private RFC-1918-Subnetze, Link-Local-Adressen, Cloud-Metadaten-Dienste und URL-Zugangsdaten.
5. **Dual-Mode-Sicherheitsarchitektur (`INV-POLICY-05`)**: Strikte Trennung zwischen Safe Mode (nur-lesend, Allowlisten) und Full Mode (expliziter Opt-In).
6. **Turn-Serialisierung pro Chat (`INV-ISOLATION-06`)**: Ein Asyncio-Mutex pro `chat_id` stellt streng serialisierte Ausführungsrunden sicher.
7. **Begrenzte Werkzeug-Obergrenzen (`INV-BOUNDED-07`)**: Feste Obergrenzen für maximale Tool-Aufrufe und autonome Runden verhindern Endlosschleifen.
8. **Ausgelagerter synchroner Dispatch (`INV-OFFLOAD-08`)**: Synchrone Werkzeughandler werden über `asyncio.to_thread` in Worker-Threads ausgeführt.
9. **Fail-Closed Modus-Koerzierung (`INV-FAILCLOSED-09`)**: Alle Modus-Argumente werden über `as_mode()` validiert; unbekannte Strings werfen sofort einen `ValueError`.
10. **48h-Sicherheits-Reaktionsziel (`INV-SLA-10`)**: Angestrebte Sicherheits-Ersteinschätzung innerhalb von 48 Stunden gemäß [SECURITY.md](SECURITY.md).

### Richtlinien für Entwickler & Qualitäts-Tore

- **Lokale Entwicklung**: Klonen Sie das Repository lokal und führen Sie die Tests in einer isolierten Python-Umgebung aus.
- **Python-Unterstützung**: Python 3.11 bis 3.13.
- **Versions-Einfrier-Richtlinie**: Versionen bleiben eingefroren; Neuerungen werden unter `## [Unreleased]` in `CHANGELOG.md` erfasst.
- **Qualitäts-Tore vor Commits**:
  - Bytecode-Prüfung: `python -m compileall -q src tests`
  - Linter & Code-Prüfung: `ruff check .`
  - Testsuite: `pytest -ra -v` (100% grün erforderlich)
- **Sicherheitsmeldungen**: Sicherheitslücken bitte nicht öffentlich melden, sondern gemäß [SECURITY.md](SECURITY.md) vertraulich einreichen (48h-Reaktionsziel).
