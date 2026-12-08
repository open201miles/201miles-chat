<img src="assets/banner.png" width="100%" alt="201miles-chat banner">

# 201miles-chat

[English](README.md) | Deutsch

[![Version](https://img.shields.io/badge/version-0.3.3-blue.svg)](pyproject.toml)
[![CI Tests](https://img.shields.io/badge/CI-GitHub%20Actions-brightgreen.svg)](.github/workflows/ci.yml)
[![Pytest Suite](https://img.shields.io/badge/tests-248%20passed%20%7C%20100%25-brightgreen.svg)](tests/)
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue.svg)](pyproject.toml)
[![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20macOS-lightgrey.svg)](pyproject.toml)
[![Architecture](https://img.shields.io/badge/architecture-100%25%20Local--First%20%7C%20Zero--Egress-success.svg)](#6-governance--laufzeit-invarianten)
[![Security](https://img.shields.io/badge/security-Dual--Mode%20Policy%20%7C%20Safe%20vs%20Full-informational.svg)](SECURITY.md)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Attribution](https://img.shields.io/badge/attribution-NOTICE-blue.svg)](NOTICE)
[![Ecosystem](https://img.shields.io/badge/ecosystem-open201miles-blueviolet.svg)](https://github.com/open201miles)
[![LLMs Context](https://img.shields.io/badge/llms.txt-ready-blue.svg)](llms.txt)
[![Third-Party Licenses](https://img.shields.io/badge/licenses-third--party%20audited-brightgreen.svg)](THIRD_PARTY_LICENSES.md)
[![Level 1 SBOM](https://img.shields.io/badge/Level%201%20SBOM-Text%20Companion-brightgreen.svg)](THIRD_PARTY_LICENSES.txt)
[![Contributing](https://img.shields.io/badge/contributing-willkommen-brightgreen.svg)](CONTRIBUTING.md)
[![Last Checked](https://img.shields.io/badge/last%20checked-2026--11--01-informational.svg)](llms.txt)

> **Backend-agnostische Python-Chat-Runtime mit isolierten Sitzungen, Modell-Adaptern, Dual-Mode-Sicherheitsarchitektur und begrenzter Werkzeug-Ausführung für lokale Agenten-Systeme.**

---

## Schnelle Navigation

1. [Executive Overview](#1-executive-overview)
2. [Kernfähigkeiten & Primitive](#2-kernfähigkeiten--primitive)
3. [Dual-Mode Sicherheitsarchitektur](#3-dual-mode-sicherheitsarchitektur)
4. [Systemarchitektur-Flussdiagramm & ASCII-Topologie](#4-systemarchitektur-flussdiagramm--ascii-topologie)
5. [End-to-End Chat- & Werkzeug-Lebenszyklus](#5-end-to-end-chat--werkzeug-lebenszyklus)
6. [Governance- & Laufzeit-Invarianten](#6-governance--laufzeit-invarianten)
7. [Geschwister-Ökosystem-Matrix](#7-geschwister-ökosystem-matrix)
8. [Installation & Voraussetzungen](#8-installation--voraussetzungen)
9. [Schnelleinstieg](#9-schnelleinstieg)
10. [Plugin-Tools & Provider-Protokoll](#10-plugin-tools--provider-protokoll)
11. [Speicher & Persistenz](#11-speicher--persistenz)
12. [Sicherheitsrichtlinie & Vertrauensmodell](#12-sicherheitsrichtlinie--vertrauensmodell)
13. [Verifikation & CI-Tests](#13-verifikation--ci-tests)
14. [Änderungshistorie & Herkunft](#14-änderungshistorie--herkunft)
15. [Zielgruppen & Auffindbarkeit](#15-zielgruppen--auffindbarkeit)
16. [Drittanbieter-Lizenzen & Transparenz](#16-drittanbieter-lizenzen--transparenz)
17. [Gesetzlicher Haftungsausschluss & Sicherheits-SLA](#17-gesetzlicher-haftungsausschluss--sicherheits-sla)
18. [Wettbewerbs-Differenzierungsmatrix & Alternativen-Vergleich](#18-wettbewerbs-differenzierungsmatrix--alternativen-vergleich)

---

<a id="sec-01"></a>
<a id="executive-overview"></a>
## 1. Executive Overview

`201miles-chat` ist eine leichtgewichtige, backend-unabhängige Chat-Orchestrierungs-Laufzeit für lokale, datenschutzwahrende und souveräne KI-Agenten-Systeme.

Im Gegensatz zu monolithischen Frameworks, die schwere Webserver (wie FastAPI) oder proprietäre Cloud-Abhängigkeiten erzwingen, agiert `201miles-chat` als einbettbare, modulare Python-Bibliothek. Sie lässt sich nahtlos in `201miles`, Desktop-Tray-Anwendungen, Terminal-CLIs oder autonome Hintergrund-Worker einbetten.

Die Runtime kapselt die Modellkommunikation, Turn-Serialisierung, mehrrundige autonome Werkzeugausführung, Kontextfenster-Verwaltung und Sitzungspersistenz – bei strikter, unumgehbarer Trennung zwischen Modell-Ausgaben und Systemressourcen.

---

<a id="sec-02"></a>
<a id="kernfähigkeiten--primitive"></a>
## 2. Kernfähigkeiten & Primitive

- **Modell-Agnostizismus:** Native, austauschbare Adapter für lokale Inferenz (Ollama), OpenAI-kompatible REST-Schnittstellen, Anthropic Claude und beschränkte CLI-Umgebungen (wie Codex).
- **Turn-Serialisierung:** Ein asyncio-Mutex pro Chat garantiert strikt sequenzielle Ausführungs-Turns je `chat_id` und verhindert Race-Conditions und History-Verfälschungen.
- **Reine Inferenz-Queue-Policy:** `select_next_ticket` wählt FIFO-Kandidaten aus und lässt wartende Hintergrundarbeit nach höchstens drei Vordergrund-Zulassungen zum Zug kommen. Die Funktion prüft den globalen Snapshot des Hosts über ein oder mehrere bereits validierte Modellziele. Queue-Zustand, Prozesskoordination, Ressourcenfreigabe, Abbruch und Modellaufruf bleiben beim Host.
- **Begrenzte Tool-Use-Schleife:** Autonome Tool-Ausführung mit wirksamen Runaway-Sicherungen: maximal 16 Tool-Aufrufe pro Turn und eine feste Obergrenze autonomer Tool-Runden.
- **Ausgelagerter synchroner Dispatch:** Synchrone Tool-Handler werden über `asyncio.to_thread` automatisch in separate Worker-Threads ausgelagert, sodass der asynchrone Event-Loop reaktionsfähig bleibt.
- **Steckbare Tool-Provider-Architektur:** Entkoppeltes `ToolProvider`-Protokoll, über das Host-Anwendungen eigene Werkzeugflächen andocken oder die integrierte `ToolRegistry` nutzen können.
- **Injizierbare Sitzungsspeicher:** Entkoppeltes `ChatStore`-Protokoll für flüchtigen In-Memory-Speicher oder transaktionssicheren SQLite-Speicher mit Write-Ahead Logging (WAL).

---

<a id="sec-03"></a>
<a id="dual-mode-sicherheitsarchitektur"></a>
## 3. Dual-Mode Sicherheitsarchitektur

`201miles-chat` erzwingt ein unverhandelbares Dual-Mode-Sicherheitsmodell:

```
                            ┌─────────────────────────────────┐
                            │     Benutzer- / Host-Aufruf     │
                            └────────────────┬────────────────┘
                                             │
                       Modus-Prüfung via as_mode() [Fail-Closed]
                                             │
                    ┌────────────────────────┴────────────────────────┐
                    ▼                                                 ▼
          ┌───────────────────┐                             ┌───────────────────┐
          │     Safe Mode     │                             │     Full Mode     │
          │  Standard / Schutz│                             │ Explizites Opt-In │
          └─────────┬─────────┘                             └─────────┬─────────┘
                    │                                                 │
    ┌───────────────┴───────────────┐                                 │
    ▼                               ▼                                 ▼
[Safe Shell]                 [Network Fetch]                 [Unbeschränkte Tools]
• Read-Only Positivliste     • SSRF-Filterung                • Beliebige Shell
• Nur Argument-Vektoren      • Sperrt Loopback & RFC-1918    • Dateimodifikation
• Shell-freie Dateileser     • Entfernt URL-Zugangsdaten     • Host-Vertrauen nötig
```

- **Safe Mode (Standard):** Beschränkt die Ausführung auf unschädliche Leseoperationen. Shell-Befehle sind auf eine unveränderliche Positivliste begrenzt und werden ohne Shell-Interpretation ausgeführt. Netzwerkabrufe prüfen Zieladressen und Weiterleitungen gegen RFC-1918-Subnetze, Link-Local- und Loopback-Ziele.
- **Full Mode (Explizites Opt-In):** Stellt unbeschränkte Schreib- und Shell-Fähigkeiten für administrative Aufgaben bereit. Der Full-Mode erfordert bewusste Aktivierung und stellt eine Vertrauensentscheidung dar.
- **Fail-Closed Modus-Validierung:** Alle Modus-Argumente werden über `as_mode()` validiert. Jeder unbekannte oder fehlerhafte Modus-String löst sofort eine Exception aus, statt stillschweigend permissive Rechte einzuräumen.

---

<a id="sec-04"></a>
<a id="systemarchitektur-flussdiagramm--ascii-topologie"></a>
## 4. Systemarchitektur-Flussdiagramm & ASCII-Topologie

```mermaid
flowchart TD
    subgraph CLIENTS["1. Host-Anwendungen & Clients"]
        CORE["201miles"]
        TRAY["Desktop Tray App"]
        CLI_HOST["CLI Assistent"]
        AGENT["Autonomer Agenten-Node"]
    end

    subgraph RUNTIME["2. ChatRuntime Kern-Engine"]
        MUTEX["Per-Chat Turn Serializer (Asyncio Lock)"]
        CTX["Kontextfenster-Kompaktierer"]
        LOOP["Begrenzte Tool-Loop-Engine (Max Rounds)"]
        CONV["Konversations-Zustandsverwaltung"]
        MUTEX --> CTX --> LOOP --> CONV
    end

    subgraph SECURITY["3. Dual-Mode Sicherheitsbereich"]
        POL["SafetyPolicy (Safe vs Full)"]
        COERCE["as_mode() Fail-Closed Validator"]
        SSRF["SSRF & Private IP Filter"]
        WHITELIST["Safe-Shell Befehls-Positivliste"]
        POL --> COERCE
        POL --> SSRF
        POL --> WHITELIST
    end

    subgraph BACKENDS["4. Universelle Modell-Backends"]
        OLLAMA["OllamaBackend (Local First)"]
        OPENAI["OpenAIBackend (REST API)"]
        ANTHROPIC["AnthropicBackend (Messages API)"]
        CLI_BE["CLIBackend (Beschränktes Codex/Claude)"]
    end

    subgraph TOOLS["5. Werkzeug-Ausführungsschicht"]
        PROTO["ToolProvider Protokoll"]
        REGISTRY["ToolRegistry"]
        SAFE_TOOLS["Eingebaute Safe Tools (read, grep, glob, web_fetch)"]
        CUSTOM_TOOLS["Host-injizierte eigene Tools"]
        EVIDENCE["Read-Evidence-Formatter (201miles.read-evidence.v1)"]
        THREAD["Ausgelagerter Worker-Thread-Pool"]
        PROTO --> REGISTRY
        REGISTRY --> SAFE_TOOLS & CUSTOM_TOOLS
        SAFE_TOOLS --> EVIDENCE
        SAFE_TOOLS & CUSTOM_TOOLS --> THREAD
    end

    subgraph STORAGE["6. Persistenz & Speicher"]
        STORE_PROTO["ChatStore Protokoll"]
        MEM_STORE["InMemoryChatStore"]
        SQLITE_STORE["SQLiteChatStore (WAL Modus)"]
        STORE_PROTO --> MEM_STORE
        STORE_PROTO --> SQLITE_STORE
    end

    CLIENTS --> RUNTIME
    RUNTIME <--> SECURITY
    RUNTIME <--> BACKENDS
    RUNTIME <--> TOOLS
    RUNTIME <--> STORAGE
```

### ASCII-Architektur-Topologieprojektion

```text
========================================================================================
[VIEW 1: HOST-ANWENDUNGEN & CLIENT-LAUFZEITEN]
----------------------------------------------------------------------------------------
 +----------------------+  +---------------------+  +--------------------------------+
 | 201miles Host     |  | Desktop Tray App    |  | Terminal CLI / Autonomer Node  |
 | (Souveräne Shell)    |  | (PySide6 / Tkinter) |  | (Worker / Batch / Daemon)      |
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
 |  [Asyncio Lock]  ──> [Context Compactor] ──> [Begrenzte Tool Loop] ──> [History Store]
 |   Turn-Mutex          Token-Budgetierung      Max 16 Calls / Turn    Turn anhängen |
 |   je chat_id          Assistant-Autorität     Max Runden-Deckel      WAL-Commit    |
 +-----------------------------+------------------------------------+-----------------+
                               |                                    |
                    (prüft Policy & Modus)                  (Modell-Dispatch)
                               v                                    v
========================================================================================
[VIEW 3: DUAL-MODE SICHERHEITSPERIMETER]            [VIEW 4: UNIVERSELLE BACKENDS]
-------------------------------------------------   ------------------------------------
 SafetyPolicy (src/miles201_chat/security.py)          ModelBackend (backend.py)
 +-----------------------------------------------+   +--------------------------------+
 | as_mode() [Fail-Closed Enum-Validierung]      |   | OllamaBackend (Local-First)    |
 |                                               |   |   - Loopback 127.0.0.1:11434   |
 | Mode.SAFE (Standard):                         |   |   - Keep-Alive Resolver Hook   |
 |   - Read-Only Positivliste ohne Shell-Interp  |   | LMStudioBackend (Local Auto)   |
 |   - Anti-SSRF Ziel- & Redirect-Prüfung        |   | HermesBackend (XML Tool Call)  |
 |   - Loopback & RFC-1918 ausgehend blockiert   |   | AnthropicBackend (Messages API)|
 | Mode.FULL (Opt-In):                           |   | OpenAIBackend (REST API)       |
 |   - Unbeschränkte Befehle & Dateimodifikation |   | CLIBackend (Sandboxed Subproc) |
 +-----------------------------------------------+   +--------------------------------+
========================================================================================
```

---

<a id="sec-05"></a>
<a id="end-to-end-chat--werkzeug-lebenszyklus"></a>
## 5. End-to-End Chat- & Werkzeug-Lebenszyklus

```mermaid
sequenceDiagram
    autonumber
    actor Host as Host-Anwendung
    participant Runtime as ChatRuntime
    participant Policy as SafetyPolicy
    participant Backend as ModelBackend
    participant Registry as ToolRegistry / Provider
    participant Store as ChatStore (SQLite)

    Host->>Runtime: process(prompt, chat_id="chat-1", mode=Mode.SAFE)
    Runtime->>Runtime: Per-Chat Turn Mutex sperren
    Runtime->>Store: get_messages(chat_id)
    Store-->>Runtime: Sitzungshistorie
    Runtime->>Runtime: Kontext kompaktieren & Prompt zusammensetzen

    loop Autonome Tool-Runden (Begrenzt <= max_tool_rounds)
        Runtime->>Registry: get_tools(mode=Mode.SAFE)
        Registry-->>Runtime: Gefilterte Tool-Definitionen
        Runtime->>Backend: chat(messages, tools)
        Backend-->>Runtime: Modell-Antwort (Text oder Tool-Calls)

        alt Modell fordert Tool-Aufrufe an (<= 16 Tools)
            loop Für jeden Tool-Aufruf
                Runtime->>Policy: Tool-Aufruf & Argumente prüfen
                alt Verletzung oder blockiert
                    Policy-->>Runtime: Ablehnung (Exception oder Fehlermeldung)
                else Zulässig
                    Runtime->>Registry: execute(tool_name, args, mode)
                    Registry->>Registry: An Worker-Thread auslagern (asyncio.to_thread)
                    Registry-->>Runtime: Tool-Ergebnis
                end
            end
            Runtime->>Runtime: Tool-Calls & Resultate an Nachrichten anhängen
        else Modell liefert finalen Antworttext
            Runtime->>Runtime: Schleife beenden
        end
    end

    Runtime->>Store: append_message(chat_id, user_msg)
    Runtime->>Store: append_message(chat_id, assistant_msg)
    Store-->>Runtime: Festgeschrieben
    Runtime->>Runtime: Per-Chat Turn Mutex freigeben
    Runtime-->>Host: Finale Assistenten-Antwort
```

---

<a id="sec-06"></a>
<a id="governance--laufzeit-invarianten"></a>
## 6. Governance- & Laufzeit-Invarianten

| # | Invariante | Beschreibung | Verifikationsmethode |
| :-: | :--- | :--- | :--- |
| **01** | **Backend Agnosticism & Zero Lock-in** | Standardisiertes `ModelBackend`-Interface erlaubt den nahtlosen Wechsel zwischen Ollama, Anthropic, OpenAI und CLI-Adaptern. | `tests/test_backends.py` |
| **02** | **Dual-Mode Policy Isolation** | Strikte Trennung zwischen Safe- und Full-Modus. Im Safe-Modus sind Shell-Schreiboperationen und Code-Mutationen dauerhaft gesperrt. | `tests/test_safety.py` |
| **03** | **Turn Serialization per Chat ID** | Asyncio-Mutex je `chat_id` verhindert Race-Conditions, kollidierende Turns und inkonsistente Verlaufsdaten. | `tests/test_runtime_regressions.py` |
| **04** | **Bounded Tool Execution & Anti-Runaway Protection** | Maximal 16 Tools pro Modell-Antwort, feste Begrenzung der Runden und konfigurierbare Kontext-Schwellenwerte. | `tests/test_tool_loop.py` |
| **05** | **Non-Blocking Offloaded Tool Dispatch** | Synchrone Tool-Callbacks laufen über `asyncio.to_thread` außerhalb des asyncio-Haupt-Loops in einem Thread-Pool. | `tests/test_tool_provider.py` |
| **06** | **Fail-Closed Strict Mode Coercion** | `as_mode()` erzwingt strikt `"safe"` oder `"full"`; unbekannte oder fehlerhafte Strings werfen sofort einen `ValueError`. | `tests/test_safety.py` |
| **07** | **Hardened SSRF & Local Address Rejection** | `web_fetch` validiert Ziel-URLs und Weiterleitungen gegen private IP-Subnetze, Loopback und eingebettete Zugangsdaten. | `tests/test_tools_security.py` |
| **08** | **Concurrency-Safe SQLite WAL Storage** | `SQLiteChatStore` nutzt Write-Ahead Logging (WAL) und kurzlebige Einzelverbindungen zur Vermeidung von Datenbanksperren. | `tests/test_session.py` |
| **09** | **Assistant Authority History Compaction** | Generierte Verlaufszusammenfassungen verbleiben strikt bei der `assistant`-Rollenautorität, um Prompt-Spoofing zu verhindern. | `tests/test_runtime_regressions.py` |
| **10** | **Cross-Platform Operating System Parity** | Windows-Befehle werden aus dem vertrauenswürdigen System32-Verzeichnis aufgelöst; Linux und macOS über Standard-POSIX-Pfade. | `tests/test_tools_security.py` |
| **11** | **Reine Inferenz-Queue-Auswahl** | Deterministische FIFO-Auswahl; bei wartender Hintergrundarbeit folgen höchstens drei Vordergrund-Zulassungen am Stück. Keine Prozess-, Ressourcen-, Abbruch- oder Dispatch-Autorität. | `tests/test_inference_queue_policy.py` |

---

<a id="sec-07"></a>
<a id="geschwister-ökosystem-matrix"></a>
## 7. Geschwister-Ökosystem-Matrix

`201miles-chat` fungiert als zentrale Konversations-Laufzeit im Ökosystem von 201miles AI und open201miles:

| Organisation | Repository | Rolle & Architektonische Synergie |
| :--- | :--- | :--- |
| `open201miles` | [system-gap-master](https://github.com/open201miles/system-gap-master) | Capability-Katalog, Lückenerkennung und architektonische Synchronisation. |
| `open201miles` | [bach](https://github.com/open201miles/bach) | Autonome Agenten-Koordination und Multi-Agenten-Ausführungskern. |
| `open201miles` | [usmc](https://github.com/open201miles/usmc) | Einheitliche Schwarm-Missionskontrolle und Flotten-Orchestrierung. |
| `open201miles` | [clutch](https://github.com/open201miles/clutch) | Deterministischer Befehls-Dispatcher und Agenten-Konnektor. |
| `open201miles` | [connectors](https://github.com/open201miles/connectors) | Abhängigkeitsfreie Standardbibliothek für Interprozess-Kommunikation. |
| `open201miles` | [open-compute](https://github.com/open201miles/open-compute) | Computer-Vision und lokale Desktop-Automatisierungs-Laufzeit. |
| `open201miles` | [convergence-reconciler](https://github.com/open201miles/convergence-reconciler) | Evidenzbasierte reziproke Transplantation zur Bewertung von Code-Varianten. |
| `open201miles` | [file-collect-sort-action](https://github.com/open201miles/file-collect-sort-action) | Deterministische Datei-Aufnahme, Kategorisierung und Pipeline. |
| `dev-bricks` | [CareCenter-for-Codex](https://github.com/dev-bricks/CareCenter-for-Codex) | Hintergrund-Wächter, Datenbank-Kompaktierung und Entwickler-Gesundheit. |
| `file-bricks` | [CloudLockFixer](https://github.com/file-bricks/CloudLockFixer) | Autonome Erkennung und Behebung von Cloud-Synchronisationssperren. |
| `file-bricks` | [ProSync](https://github.com/file-bricks/ProSync) | Robuste bidirektionale Datei-Synchronisations-Engine mit Konfliktverfolgung. |
| `open201miles` | [clip-storyboard-director](https://github.com/open201miles/clip-storyboard-director) | Lokaler KI-Storyboard-Director und Video-Pipeline-Orchestrator. |
| `file-bricks` | [FolderHome](https://github.com/file-bricks/FolderHome) | Hochleistungs-Desktop-Workspace-Navigator und lokaler Verzeichnis-Launchpad. |
| `open201miles` | [open-ocean](https://github.com/open201miles/201miles-adaptive-installer) | Umfassender Multi-Repo-Test-Korpus und Testbett fuer autonome Systeme. |
| `open201miles` | [decision-clicker](https://github.com/open201miles/decision-clicker) | Interaktiver Entscheidungs-Logger und Richtlinien-Klicker fuer Agenten-Governance. |
| `dev-bricks` | [githubbot](https://github.com/dev-bricks/githubbot) | Autonome Multi-Org-GitHub-Verwaltung, Repository-Hygiene und Sichtbarkeits-Bot. |
| `open201miles` | [.github](https://github.com/open201miles/.github) | Dachorganisations-Richtlinien, Community-Governance und gemeinsame Standards. |

---

<a id="sec-08"></a>
<a id="installation--voraussetzungen"></a>
## 8. Installation & Voraussetzungen

### Systemvoraussetzungen
- Python 3.11, 3.12 oder 3.13
- Linux, macOS oder Windows

### Installation via pip
```bash
# Basispaket installieren
pip install -e .

# Mit Entwicklungs- und Test-Abhängigkeiten
pip install -e ".[dev]"

# Mit optionalen Such- und HTML-Extraktions-Abhängigkeiten
pip install -e ".[search,html]"
```

---

<a id="sec-09"></a>
<a id="schnelleinstieg"></a>
## 9. Schnelleinstieg

```python
import asyncio
from miles201_chat import ChatRuntime, OllamaBackend, SQLiteChatStore

async def main():
    # 1. Lokales Backend initialisieren
    backend = OllamaBackend(default_model="qwen3.5:35b-a3b")

    # 2. Dauerhaften SQLite-Speicher konfigurieren
    store = SQLiteChatStore()

    # 3. Souveräne Laufzeit instanziieren
    runtime = ChatRuntime(
        backend=backend,
        store=store,
        system_prompt="Du bist ein autonomer Assistent im souveränen Local-First-Betrieb.",
    )

    # 4. Turn sicher ausführen
    response = await runtime.process(
        text="Fasse den aktuellen Systemstatus zusammen.",
        chat_id="user-session-01",
    )
    print("Assistent:", response)

if __name__ == "__main__":
    asyncio.run(main())
```

<a id="optional-loop-mode"></a>
### Optionaler Loop-Modus und Zielprüfung (API 0.3.3)

In einem asynchronen Host mit einer bereits konfigurierten `ModelBackend`-Instanz namens `backend`:

```python
runtime = ChatRuntime(backend, auto_continue=3, goal="Check every requested item")
result = await runtime.process_result("Work through the checklist", chat_id="loop-example")
print(result.answer, result.status)
```

- Defaults sind `auto_continue=0` und `goal=""`. Ohne positives Budget beendet die erste
  Antwort ohne Tool-Calls den Turn; auch ein gesetztes Ziel löst dann keine Prüfung aus.
- `auto_continue=N` erlaubt höchstens N zusätzliche Modellaufrufe nach Antworten ohne
  Tool-Calls. Normale Antworten erhalten `AUTO_NUDGE`. Die erste eigenständige
  Abschlussantwort `FERTIG` (Groß-/Kleinschreibung egal, optional mit `.` oder `!`)
  erhält bei gesetztem Ziel einmal `GOAL_CHECK`. Beide Prompts verbrauchen dasselbe Budget;
  eine Zielprüfung benötigt Restbudget. Anderer Text mit FERTIG zählt nicht als Abschluss.
- Ist die Antwort nach dieser Prüfung noch unvollständig, folgt weiterer Nachschub,
  solange Budget bleibt. Ein erneutes `FERTIG` beendet den Lauf ohne zweite Prüfung.
- Ohne Ziel beendet schon das erste `FERTIG` den Lauf. Ein unerledigter Lauf am Budgetende
  liefert über `process_result` den Status `RunStatus.AUTO_LIMIT`; `process` liefert nur den Antworttext.
- Tool-Calls haben die separate Grenze `max_tool_rounds`: Sie verbrauchen kein
  Nachschubbudget und lösen selbst keine Zielprüfung aus. Fehler und Werkzeuggrenzen können früher stoppen.
  Backends mit `manages_own_tools=True` umgehen diesen Runtime-Loop und werden einmal aufgerufen.
- `auto_used` und `goal_checked` werden pro Aufruf zurückgesetzt und nicht persistiert.
  Verschiedene `chat_id` können parallel laufen; Turns derselben ID werden serialisiert.
  Die Bibliotheks-API ergänzt keine CLI, keinen Ticker und keinen dauerhaften Hintergrundauftrag.
  Ein Modellmarker ist kein unabhängiger Beweis der Zielerfüllung.

Paket, Runtime, Modulmanifeste und SKILL teilen die eingefrorene Version 0.3.3;
SECURITY unterstützt deren 0.3.x-Linie. Änderungen bleiben unter Unreleased, ohne Release-Freigabe.

### Ollama-Keep-Alive und Host-Lock-Awareness

Der statische Wert `keep_alive` bleibt verfügbar. Hosts, die eine aktuelle
Lock- oder Kapazitätsentscheidung benötigen, können einen synchronen,
parameterlosen `keep_alive_resolver` injizieren:

```python
from miles201_chat import OllamaBackend, create_backend

def keep_alive_resolver() -> str | int | None:
    return "10m" if host_allows_model_residency() else None

backend = OllamaBackend(
    keep_alive="10m",
    keep_alive_resolver=keep_alive_resolver,
)

# Die Factory bietet dieselbe Host-Schnittstelle:
backend = create_backend(
    {"type": "ollama", "keep_alive": "10m"},
    keep_alive_resolver=keep_alive_resolver,
)
```

Der Resolver läuft einmal pro Ollama-Chat-Request. Sein Rückgabewert ersetzt
den statischen Wert; `None`, ungültige Werte oder Resolver-Fehler lassen das
Feld `keep_alive` weg (fail-closed). Ohne Resolver bleibt das bisherige
statische Verhalten unverändert. Der Host besitzt den gesamten Lock- und
Kapazitätszustand.

---

<a id="sec-10"></a>
<a id="plugin-tools--provider-protokoll"></a>
## 10. Plugin-Tools & Provider-Protokoll

Eigene Tools definieren und an die Runtime anhängen über die erweiterbare `ToolRegistry`:

```python
from miles201_chat import Mode, ToolRegistry, tool_def

def weather_handler(name: str, args: dict, mode: Mode, policy) -> str:
    location = args.get("location", "Berlin")
    return f"Wetter in {location}: 21°C, sonnig."

registry = ToolRegistry()
registry.register(
    definition=tool_def(
        name="get_weather",
        description="Ruft aktuelle Wetterdaten für einen Ort ab.",
        properties={"location": {"type": "string", "description": "Name der Stadt"}},
        required=["location"],
    ),
    handler=weather_handler,
    modes={Mode.SAFE, Mode.FULL},
)
```

Host-Anwendungen mit eigener Dispatch-Infrastruktur können das `ToolProvider`-Protokoll (`get_tools(mode)` und `execute(name, args, mode)`) direkt implementieren, ohne `ToolRegistry` zu instanziieren.

Für prüfbare Auszüge kann ein Host optional `miles201_chat.read_evidence.format_read_evidence` verwenden. Die Funktion liefert einen JSON-String nach dem versionierten Schema `201miles.read-evidence.v1` mit tatsächlichen Zeilennummern, Zeichenoffsets je Zeile, explizitem EOF-/Abschneidestatus und Fortsetzungscursor. Offsets zählen Unicode-Codepoints im Zeileninhalt; Zeilentrenner zählen nicht mit. Ein abschließendes CR in einem Chunk ohne bestätigtes EOF bleibt offen, bis der nächste Chunk oder das bestätigte EOF klärt, ob es zu CRLF gehört oder ein eigenständiger CR-Zeilentrenner ist. Ein SHA-256 der Quelle erscheint nur, wenn der Reader eine vollständige Dateilesung bestätigt und die Projektion nicht abgeschnitten wurde. Der Helper formatiert ausschließlich vom Host gelieferte Metadaten: Er liest keine Dateien oder Pfade und vergibt keine Leserechte. Bestehende Reader und ihre bisherigen Textausgaben bleiben unverändert.

```python
from miles201_chat.read_evidence import format_read_evidence

# Begrenzten, quellenverorteten Textauszug mit Fortsetzungscursor formatieren
evidence_json = format_read_evidence(
    text="print('Hallo, souveräne Welt!')\n",
    start_line=1,
    source_eof=True,
    source_complete=True,
    source_sha256="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
)
```

---

<a id="sec-11"></a>
<a id="speicher--persistenz"></a>
## 11. Speicher & Persistenz

`201miles-chat` entkoppelt die Speicherung vollständig über das `ChatStore`-Protokoll:
- **`InMemoryChatStore`:** Flüchtiger Speicher für Tests, zustandslose Dienste und einmalige CLI-Sitzungen.
- **`SQLiteChatStore`:** Dauerhafter SQLite-Speicher auf der Festplatte mit aktiviertem Write-Ahead Logging (WAL), Verbindungspooling je Operation und automatischem Rollback bei Fehlern.

```python
from miles201_chat import SQLiteChatStore

# Öffnet standardmäßig ~/.201miles/chat.db oder einen benutzerdefinierten Pfad
store = SQLiteChatStore(db_path="/pfad/zu/custom_chat.db")
```

Für unbegleiteten Schleifenbetrieb, strukturierte Ergebnisse und Aufgabenplanung mit vorhandenen Store-Adaptern siehe [Planung und Laufergebnisse](docs/PLANNING.md).

---

<a id="sec-12"></a>
<a id="sicherheitsrichtlinie--vertrauensmodell"></a>
## 12. Sicherheitsrichtlinie & Vertrauensmodell

`201miles-chat` ist von Grund auf für hochsicheren lokalen Betrieb konzipiert:
- Unprivilegierter Betrieb im Benutzer-Modus;
- Strikte SSRF-Blockierung bei ausgehenden Web-Abrufen;
- Sandbox-geschützte CLI-Backends verhindern unautorisierte Schreiboperationen;
- Details zum Melden von Sicherheitslücken, 48-Stunden-SLA und Kontaktdaten finden sich in [SECURITY.md](SECURITY.md).

---

<a id="sec-13"></a>
<a id="verifikation--ci-tests"></a>
## 13. Verifikation & CI-Tests

Ausführung der gesamten automatisierten Testsuite inklusive Vertragstests und Linting:

```powershell
# UTF-8 Encoding in PowerShell setzen
$env:PYTHONIOENCODING="utf-8"

# Vollständige Pytest-Suite ausführen
pytest

# Code-Stil und Formatierung prüfen
ruff check .

# Paket-Distribution validieren
python -m build --sdist --wheel
```

---

<a id="sec-14"></a>
<a id="änderungshistorie--herkunft"></a>
## 14. Änderungshistorie & Herkunft

- **Herkunft:** Entkoppelt und bereinigt aus BACH `hub/_services/chat/chat_runtime.py` und `hub/_services/llm/model_backend.py`. Alle monolithischen Datenbank- und Server-Bindungen wurden entfernt.
- **Lizenz:** Lizenziert unter der freien [MIT-Lizenz](LICENSE).
- **Changelog:** Die detaillierte Versionshistorie und Meilensteine werden in [CHANGELOG.md](CHANGELOG.md) geführt.

---

<a id="sec-15"></a>
<a id="zielgruppen--auffindbarkeit"></a>
## 15. Zielgruppen & Auffindbarkeit

`201miles-chat` erfüllt spezifische Anforderungen verschiedener Entwicklergruppen und Unternehmensdomänen:

### Zielgruppen- & Anwender-Profile
- **[PERSONA-01] Entwickler autonomer Agenten:** Benötigen deterministische Werkzeugaufrufe, strikte Schleifenbegrenzung (maximal 16 Runden) und sequentielle Sitzungsverarbeitung ohne unkontrollierte Rekursionsrisiken.
- **[PERSONA-02] Desktop- & Tray-App-Entwickler:** Benötigen eine einbettbare, asynchrone Chat-Engine, die ressourcenschonend im Prozess läuft, ohne eigenständige Serverdienste starten zu müssen.
- **[PERSONA-03] Datenschutzorientierte Enterprise-Architekten:** Benötigen vollständige Zero-Egress-Garantien ohne Cloud-Abflüsse und mit mathematisch nachweisbaren SSRF-Schutzgrenzen.
- **[PERSONA-04] Lokale LLM- & Ollama-Power-User:** Benötigen direkte, latenzarme Anbindung an Ollama, LM Studio und Hermes-Backends mit automatischer Modellerkennung und Fallback-Verhalten.

### Relevante Suchbegriffe & Auffindbarkeit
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
<a id="drittanbieter-lizenzen--transparenz"></a>
## 16. Drittanbieter-Lizenzen & Transparenz

`201miles-chat` minimiert Abhängigkeiten, um maximale Einbettbarkeit zu gewährleisten und Angriffsflächen der Lieferkette zu eliminieren:
- **Kern-Laufzeit-Abhängigkeit:** `httpx` (BSD-3-Clause) - reine HTTP-Transportschicht.
- **Optionale Erweiterungen:** `duckduckgo-search` (MIT) und `lxml` (BSD-3-Clause / ZPL 2.1).
- **Build- & Qualitätswerkzeuge:** `setuptools` (MIT), `pytest` (MIT), `pytest-asyncio` (Apache-2.0), `ruff` (MIT / Apache-2.0).
- **Kanonischer Attributionshinweis:** Urheberrechte, Autorenschaft und Dachbeziehungen sind in [NOTICE](NOTICE) dokumentiert.
- **Level 1 SBOM Plain-Text Begleitdokument:** Vollständiges Lizenzinventar, Invarianten-Mapping und Nachweise liegen in [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
- **Laufzeit-Governance-Invarianten:** Geschützt durch `INV-LOCAL-01` (100% Local-First & Zero-Egress), `INV-UNPRIV-02` (Unprivileged RunAsInvoker) und `INV-LOOPBACK-03` (Loopback-Only IPC).
- Alle Lizenztexte, Abhängigkeitsübersichten und Sicherheitsgarantien sind dokumentiert in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) und [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).

---

<a id="sec-17"></a>
<a id="gesetzlicher-haftungsausschluss--sicherheits-sla"></a>
## 17. Gesetzlicher Haftungsausschluss & Sicherheits-SLA

### Gesetzlicher Haftungsausschluss (§ 521 BGB)

Die Bereitstellung dieser Software erfolgt als unentgeltliche Open-Source-Leistung gemäß deutschem Recht (§ 521 BGB - Gefälligkeitsrecht / unentgeltliche Zuwendung). Die Haftung ist auf Vorsatz und grobe Fahrlässigkeit beschränkt. Es wird keine Gewähr für Mängelfreiheit oder unterbrechungsfreie Funktionsfähigkeit übernommen.

### Verbindliche 48-Stunden Sicherheits-Reaktionsfrist (SLA)

Wir behandeln Sicherheitslücken, Sandbox-Bypasses, SSRF-Risiken und Tool-Runaway-Probleme mit höchster Dringlichkeit:
- **Eingangsbestätigung:** Innerhalb von maximal **48 Stunden** nach Eingang der Meldung.
- **Triage & Risikobewertung:** Innerhalb von **5 Werktagen** mit konkreter Behebungsplanung.
- **Koordinierte Behebung:** Sicherheits-Fixes werden lokal plattformübergreifend validiert und koordiniert veröffentlicht.
- **Meldewege:** Vertrauliche Meldungen via [GitHub Security Advisories](https://github.com/open201miles/201miles-chat/security/advisories/new) oder per E-Mail an `lukisch@users.noreply.github.com`. Ausführliche Informationen in [SECURITY.md](SECURITY.md).

---

<a id="sec-18"></a>
<a id="wettbewerbs-differenzierungsmatrix--alternativen-vergleich"></a>
## 18. Wettbewerbs-Differenzierungsmatrix & Alternativen-Vergleich

`201miles-chat` wurde für Entwickler konzipiert, die eine souveräne, deterministische und sichere lokale Chat-Laufzeit anstelle monolithischer, cloud-abhängiger Frameworks benötigen:

| Evaluierungsdimension | 201miles-chat (open201miles) | LangChain Agents | LlamaIndex | Microsoft AutoGen | Direkte Vendor-SDKs |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Local-First & Zero-Egress** | **Primäre Architektur (INV-01)** | Cloud-First / Telemetrie | Cloud-First / Observability | Cloud/Enterprise | Nur Cloud-API |
| **Duales Sicherheitsmodell (Safe/Full)** | **Integriert (Fail-Closed INV-05/09)**| Add-on Middleware | Keine (Host-Rechte) | Nur Docker/Sandbox | Keine |
| **Feste Obergrenzen für Tool-Loops**| **Harter Deckel (Max 16 Tools INV-07)** | Konfigurierbarer Soft-Cap| Konfigurierbare Schleife | Gefahr von Endlosschleifen | Manuelle Eigenentwicklung |
| **Anti-SSRF & IP-Filterung** | **Nativ RFC-1918 & Loopback gesperrt** | Keine (Nutzer-Pflicht) | Keine | Keine | Keine |
| **Sitzungs-Turn-Serialisierung** | **Asyncio Mutex je chat_id (INV-06)** | Keine (Race Conditions) | Keine | Asyncio Actor Pattern | Manuelle Eigenentwicklung |
| **Minimale Kern-Abhängigkeiten** | **Nur httpx (1 externe Abhängigkeit)** | 100+ transitive Pakete | 50+ transitive Pakete | 30+ Pakete | Minimal (nur SDK) |
| **Serverlose In-Process-Einbettung**| **Reine Bibliothek (Kein FastAPI)** | Server/Orchestrator | Server/Orchestrator | Multi-Agent Runner | Einbettbar |
| **Native Multi-Backend-Unterstützung**| **Ollama, LM Studio, Hermes, CLI** | Breites Ökosystem | RAG-fokussiert | OpenAI-fokussiert | Einzelner Vendor |
| **SQLite WAL Persistenz** | **Steckbares ChatStore-Protokoll** | Externe Connectors | Externe Vektor-DBs | In-Memory / CosmosDB | Keine |
| **Verifizierbare Invarianten (INV 1-10)**| **100% Vertragstest-gesichert** | Keine | Keine | Keine | Keine |
