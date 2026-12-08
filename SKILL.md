# SKILL — 201miles-chat

**Typ:** Library-Modul (Python, MIT)
**Bündel:** core, core-web
**Version:** 0.3.3
**Status:** Staging / Public Candidate

Die Version bezeichnet denselben API-Stand wie Paket, `__version__` und beide
Modulmanifeste; sie ist keine unabhängige Skill-Version. Die eingefrorene
Version 0.3.3 bleibt bestehen, Änderungen stehen im Changelog unter Unreleased.
SECURITY unterstützt entsprechend die 0.3.x-Linie. Dies erteilt keine Release-Freigabe.

## Was dieses Modul tut

`201miles-chat` stellt eine backend-agnostische Chat-Runtime bereit.
Es ist die LLM-Schicht der Sovereign Core-Shell — entkoppelt von FastAPI,
BACH und jeder anderen Hosting-Infrastruktur.

## Wichtigste Einstiegspunkte

```python
from miles201_chat import ChatRuntime, OllamaBackend, create_backend
```

## Optionaler Loop-Modus und Zielprüfung

```python
runtime = ChatRuntime(backend, auto_continue=3, goal="Check every requested item")
result = await runtime.process_result("Work through the checklist", chat_id="loop-example")
print(result.answer, result.status)
```

`backend` ist eine vom Host konfigurierte `ModelBackend`-Instanz; der Aufruf erfolgt
in einem asynchronen Host. Für den API-Stand 0.3.3 gelten dieselben Regeln wie in
[README_de.md](README_de.md#optional-loop-mode):

- Defaults: `auto_continue=0`, `goal=""`. Ohne positives Budget endet die erste
  Antwort ohne Tool-Call; auch ein gesetztes Ziel löst dann keine Prüfung aus.
- `auto_continue=N` erlaubt höchstens N zusätzliche Modellaufrufe nach Antworten
  ohne Tool-Call. Normale Antworten erhalten `AUTO_NUDGE`; die erste eigenständige
  Abschlussantwort `FERTIG` (auch klein geschrieben, mit Punkt oder Ausrufezeichen)
  erhält bei gesetztem Ziel einmal `GOAL_CHECK`. Beide verbrauchen dasselbe Budget.
  Eine Zielprüfung ist nur möglich, solange Budget übrig ist.
- Nach der Prüfung führt eine Antwort ohne Abschlussmarker zu weiterem Nachschub,
  solange Budget bleibt. Ein erneutes `FERTIG` beendet den Lauf ohne zweite Prüfung;
  ohne Ziel beendet schon das erste `FERTIG`. Bei unerledigtem Lauf am Budgetende
  liefert `process_result` den Status `AUTO_LIMIT`; `process` liefert nur den Antworttext.
- Tool-Calls laufen separat bis `max_tool_rounds`; sie verbrauchen kein Nachschubbudget
  und lösen selbst keine Zielprüfung aus. Fehler und Werkzeuggrenzen können früher stoppen.
  Backends mit `manages_own_tools=True` umgehen diesen Runtime-Loop und werden einmal aufgerufen.
- `auto_used` und `goal_checked` gelten nur für den aktuellen Aufruf und werden nicht
  persistiert. Verschiedene `chat_id` können parallel laufen, dieselbe ID wird serialisiert.
  Dies ist eine Bibliotheks-API, kein CLI-, Ticker- oder dauerhafter Hintergrundauftrag;
  ein Modellmarker ist kein unabhängiger Beweis der Zielerfüllung.

## Erweiterungspunkte

- **Neues Backend:** Klasse von `ModelBackend` ableiten, `chat/list_models/get_default_model` implementieren.
- **Plugin-Tool:** `registry.register(definition, handler, modes)`.
- **Asynchroner Tool-Dispatcher:** `ChatRuntime(..., tool_dispatcher=async_fn)` überschreibt optional den Standardpfad `asyncio.to_thread(registry.execute, ...)`.
- **Eigener Store:** Klasse nach `ChatStore`-Protocol implementieren.
- **Eigene Safety-Policy:** `SafetyPolicy(extra_blocked_prefixes=…)`.
- **Ollama-Host-Seam:** `OllamaBackend` und `create_backend` akzeptieren den
  optionalen synchronen `keep_alive_resolver() -> str | int | None`. Er wird
  pro Request ausgewertet; `None`, ungültige Werte oder Fehler lassen
  `keep_alive` weg. Ohne Resolver bleibt der statische Wert unverändert.

## Sicherheitsgrenzen

- Safe Mode reduziert Fähigkeiten, ist aber kein Ersatz für Host-Autorisierung,
  Betriebssystemrechte oder Egress-Regeln.
- Full Mode erlaubt Shell- und Schreibzugriff und darf nur für vertrauenswürdige
  Nutzer in einer isolierten Umgebung aktiviert werden.
- Der Host muss `chat_id` mandantenfest zuordnen und eigene Tools prüfen.
- Sovereign-Orchestrierung und Multi-Agent-Ausführung bleiben beim Homebase-Host;
  dieses Modul ist ausschließlich die wiederverwendbare Chat-Bibliothek.

## Abhängigkeiten

- Pflicht: `httpx`
- Optional: `duckduckgo-search` (web_search-Tool), `lxml` (HTML-Extraktion)

## Verifikation

```bash
pytest -q
ruff check src tests
python -m build --sdist --wheel
```

## Provenance

BACH `hub/_services/chat/chat_runtime.py` + `hub/_services/llm/model_backend.py`
(read-only; BACH-Bindings herausgelöst; Store + Registry injizierbar)
