"""
Tool-Registry und eingebaute generische Tools für 201miles-chat.

Provenance: extrahiert aus BACH hub/_services/chat/chat_runtime.py (read-only).
Änderungen:
  - BACH-spezifische Tools (bach_command, task_manage, maintain, foerderbericht,
    delegate via CLI) entfernt — werden als externe Plugins injiziert.
  - system_status: macOS-spezifische Befehle als optionaler Pfad;
    plattformneutrale Basis zuerst.
  - Tool-Registry als injizierbares Objekt.
"""

import json
import ipaddress
import os
import re
import shlex
import socket
import subprocess
import threading
import urllib.parse
from typing import Any, Callable, Protocol, runtime_checkable

from miles201_chat.security import Mode, SafetyPolicy, as_mode, default_policy, CMD_TIMEOUT


# ---------------------------------------------------------------------------
# Hilfsfunktionen
# ---------------------------------------------------------------------------

_SHELL_METACHARS = frozenset(";|&<>`$(){}[]")
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_MAX_REDIRECTS = 5
_MAX_FETCH_BYTES = 1_000_000


def has_shell_metacharacters(cmd: str) -> bool:
    """True, wenn ein Safe-Mode-Befehl Shell-Kontrollzeichen enthält."""
    return any(ch in _SHELL_METACHARS for ch in cmd)


def split_command(cmd: str) -> list[str]:
    """Shell-freie argv-Aufteilung für Safe-Mode-Befehle."""
    return shlex.split(cmd, posix=(os.name != "nt"))


def _read_bounded(pipe, buffer: bytearray, limit: int) -> None:
    """Drain a process pipe while retaining at most ``limit`` bytes."""
    if pipe is None:
        return
    try:
        while chunk := pipe.read(8192):
            remaining = limit - len(buffer)
            if remaining > 0:
                buffer.extend(chunk[:remaining])
    except (OSError, ValueError):
        pass
    finally:
        try:
            pipe.close()
        except (OSError, ValueError):
            pass


def _run_process_bounded(command, *, shell: bool, timeout: int) -> str:
    """Run a process while continuously draining output into bounded buffers."""
    timeout = min(max(timeout, 5), 120)
    try:
        proc = subprocess.Popen(
            command,
            shell=shell,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        stdout = bytearray()
        stderr = bytearray()
        readers = [
            threading.Thread(target=_read_bounded, args=(proc.stdout, stdout, 4_000), daemon=True),
            threading.Thread(target=_read_bounded, args=(proc.stderr, stderr, 4_000), daemon=True),
        ]
        for reader in readers:
            reader.start()
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)
            return f"Timeout nach {timeout}s"
        finally:
            for reader in readers:
                reader.join(timeout=2)
            for pipe in (proc.stdout, proc.stderr):
                try:
                    pipe.close()
                except (AttributeError, OSError, ValueError):
                    pass
        out = bytes(stdout).decode("utf-8", errors="replace")
        error_text = bytes(stderr).decode("utf-8", errors="replace")
        if error_text:
            out += "\n[stderr] " + error_text
        return (out or "(keine Ausgabe)")[:4_000]
    except subprocess.TimeoutExpired:
        return f"Timeout nach {timeout}s"
    except Exception as e:
        return f"Fehler: {e}"


def run_argv(argv: list[str], timeout: int = CMD_TIMEOUT) -> str:
    """Befehl ohne Shell ausführen, Ausgabe zurückgeben (max 4 000 Zeichen)."""
    return _run_process_bounded(argv, shell=False, timeout=timeout)


def run_shell(cmd: str, timeout: int = CMD_TIMEOUT) -> str:
    """Shell-Befehl ausführen, Ausgabe zurückgeben (max 4 000 Zeichen)."""
    return _run_process_bounded(cmd, shell=True, timeout=timeout)


def _validate_public_http_url(url: str) -> None:
    """Reject non-HTTP and non-public destinations before a fetch.

    Every redirect target is validated again by ``_fetch_http_limited``.  The
    host application's egress policy remains the final boundary against DNS
    rebinding, but local, private, link-local and reserved addresses are never
    accepted directly.
    """
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("nur http:// und https:// URLs erlaubt")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Anmeldedaten in URLs sind nicht erlaubt")
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("URL enthält keinen Hostnamen")
    normalized = hostname.rstrip(".").lower()
    if normalized == "localhost" or normalized.endswith(".localhost"):
        raise ValueError("lokale Ziele sind nicht erlaubt")
    try:
        infos = socket.getaddrinfo(hostname, parsed.port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Hostname nicht auflösbar: {hostname}") from exc
    addresses = {info[4][0].split("%", 1)[0] for info in infos}
    if not addresses:
        raise ValueError(f"Hostname nicht auflösbar: {hostname}")
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise ValueError(f"Ungültige Zieladresse: {address}") from exc
        if not ip.is_global:
            raise ValueError(f"nicht-öffentliche Zieladresse blockiert: {address}")


def _fetch_http_limited(url: str, max_bytes: int) -> tuple[bytes, str]:
    """Fetch a public URL with per-hop validation and a bounded body."""
    import httpx

    current = url
    headers = {"User-Agent": "201miles-chat/0.1"}
    with httpx.Client(timeout=15, follow_redirects=False, headers=headers) as client:
        for redirect_count in range(_MAX_REDIRECTS + 1):
            _validate_public_http_url(current)
            with client.stream("GET", current) as response:
                if response.status_code in _REDIRECT_STATUSES:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("Redirect ohne Location-Header")
                    if redirect_count >= _MAX_REDIRECTS:
                        raise ValueError("zu viele Redirects")
                    current = urllib.parse.urljoin(current, location)
                    continue
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                body = bytearray()
                for chunk in response.iter_bytes():
                    remaining = max_bytes - len(body)
                    if remaining <= 0:
                        break
                    body.extend(chunk[:remaining])
                    if len(chunk) > remaining:
                        break
                return bytes(body), content_type
    raise ValueError("Abruf konnte nicht abgeschlossen werden")


def tool_def(name: str, desc: str, props: dict, required: list = None) -> dict:
    """Hilfsfunktion: Tool-Definition im OpenAI-Format erzeugen."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": props,
                "required": required or [],
            },
        },
    }


# ---------------------------------------------------------------------------
# Eingebaute generische Tool-Definitionen
# ---------------------------------------------------------------------------

BUILTIN_TOOLS_SAFE = [
    tool_def(
        "list_directory",
        "Dateien und Ordner in einem Verzeichnis auflisten",
        {
            "path": {"type": "string", "description": "Verzeichnispfad"},
            "details": {"type": "boolean", "description": "Ausführlich mit Größe"},
        },
    ),
    tool_def(
        "read_file",
        "Inhalt einer Datei lesen (max 200 Zeilen)",
        {
            "path": {"type": "string", "description": "Dateipfad"},
            "lines": {"type": "integer", "description": "Max Zeilen (Standard 50)"},
        },
        ["path"],
    ),
    tool_def(
        "search_text",
        "In Dateien nach einem literalen Textmuster suchen",
        {
            "pattern": {"type": "string", "description": "Literaler Suchtext"},
            "path": {"type": "string", "description": "Suchpfad"},
            "recursive": {"type": "boolean", "description": "Rekursiv"},
        },
        ["pattern"],
    ),
    tool_def("system_status", "Systemstatus: Plattform, Disk und Last", {}),
    tool_def("get_datetime", "Aktuelles Datum und Uhrzeit abfragen", {}),
    tool_def(
        "safe_shell",
        "Lesenden Shell-Befehl ausführen (Safe-Whitelist)",
        {
            "command": {"type": "string", "description": "Shell-Befehl"},
        },
        ["command"],
    ),
    tool_def(
        "web_search",
        "Im Internet suchen (DuckDuckGo)",
        {
            "query": {"type": "string", "description": "Suchanfrage"},
            "max_results": {"type": "integer", "description": "Max Ergebnisse (Standard 5)"},
        },
        ["query"],
    ),
    tool_def(
        "web_fetch",
        "Inhalt einer URL abrufen",
        {
            "url": {"type": "string", "description": "URL"},
            "extract_text": {"type": "boolean", "description": "Nur Text extrahieren"},
            "max_chars": {"type": "integer", "description": "Max Zeichen (Standard 4000)"},
        },
        ["url"],
    ),
    tool_def(
        "weather",
        "Aktuelles Wetter abfragen (wttr.in)",
        {
            "location": {"type": "string", "description": "Ort oder Koordinaten"},
        },
        ["location"],
    ),
    tool_def(
        "file_info",
        "Informationen zu einer Datei oder einem Ordner",
        {
            "path": {"type": "string", "description": "Pfad"},
        },
        ["path"],
    ),
]

BUILTIN_TOOLS_FULL_ONLY = [
    tool_def(
        "read_file_write",
        "Datei schreiben oder anlegen",
        {
            "path": {"type": "string", "description": "Dateipfad"},
            "content": {"type": "string", "description": "Dateiinhalt"},
        },
        ["path", "content"],
    ),
    tool_def(
        "edit_file",
        "Text in einer Datei ersetzen",
        {
            "path": {"type": "string", "description": "Dateipfad"},
            "old_text": {"type": "string", "description": "Zu ersetzender Text"},
            "new_text": {"type": "string", "description": "Neuer Text"},
            "all": {"type": "boolean", "description": "Alle Vorkommen"},
        },
        ["path", "old_text", "new_text"],
    ),
    tool_def(
        "create_directory",
        "Ordner anlegen (inkl. Elternordner)",
        {
            "path": {"type": "string", "description": "Ordnerpfad"},
        },
        ["path"],
    ),
    tool_def(
        "execute_command",
        "Beliebigen Shell-Befehl ausführen (nur Full-Modus)",
        {
            "command": {"type": "string", "description": "Shell-Befehl"},
            "timeout": {"type": "integer", "description": "Timeout in Sekunden"},
        },
        ["command"],
    ),
]

BUILTIN_TOOLS_FULL = BUILTIN_TOOLS_SAFE + BUILTIN_TOOLS_FULL_ONLY


# ---------------------------------------------------------------------------
# Tool-Registry
# ---------------------------------------------------------------------------


@runtime_checkable
class ToolProvider(Protocol):
    """What ``ChatRuntime`` needs from whatever supplies its tools.

    ``ToolRegistry`` below is the batteries-included implementation.  A host
    application that owns its own tool surface (BACH routes ``bach_command``
    into 110+ handlers) can satisfy this protocol instead of subclassing.
    """

    def get_tools(self, mode: Mode) -> list[dict]:
        """Tool definitions (OpenAI format) available in ``mode``."""
        ...

    def execute(self, name: str, args: Any, mode: Mode) -> str:
        """Run one tool and return its result as text. Must not raise."""
        ...


class ToolRegistry:
    """Erweiterbare Tool-Registry.

    Eingebaute Tools sind bereits registriert. Externe Plugins (z. B.
    BACH-Handler) werden via ``register`` hinzugefügt.

    Beispiel::

        registry = ToolRegistry()
        registry.register(
            definition=tool_def("my_tool", "Beschreibung", {"x": {...}}),
            handler=my_handler_fn,
            modes={Mode.SAFE, Mode.FULL},
        )
    """

    def __init__(self, policy: SafetyPolicy = None):
        self._policy = policy or default_policy
        # name → handler-Funktion
        self._handlers: dict[str, Callable] = {}
        # name → Modes, in denen das Tool verfügbar ist
        self._modes: dict[str, set[Mode]] = {}
        # name → Tool-Definition (OpenAI-Format)
        self._definitions: dict[str, dict] = {}
        self._register_builtins()

    @property
    def policy(self) -> SafetyPolicy:
        """Policy passed to built-in and plugin handlers."""
        return self._policy

    @policy.setter
    def policy(self, value: SafetyPolicy) -> None:
        self._policy = value

    def _register_builtins(self):
        for td in BUILTIN_TOOLS_SAFE:
            name = td["function"]["name"]
            self._definitions[name] = td
            self._modes[name] = {Mode.SAFE, Mode.FULL}
            self._handlers[name] = self._builtin_exec
        for td in BUILTIN_TOOLS_FULL:
            name = td["function"]["name"]
            if name not in self._definitions:
                self._definitions[name] = td
                self._modes[name] = {Mode.FULL}
                self._handlers[name] = self._builtin_exec

    def register(
        self,
        definition: dict,
        handler: Callable,
        modes: set | None = None,
    ) -> None:
        """Plugin-Tool registrieren.

        Args:
            definition: Tool-Definition im OpenAI-Format (``tool_def(…)``).
            handler: Callable ``(name, args, mode, policy) -> str``.
            modes: In welchen Modi verfügbar; Default: beide.
        """
        name = definition["function"]["name"]
        self._definitions[name] = definition
        self._handlers[name] = handler
        self._modes[name] = {Mode.SAFE, Mode.FULL} if modes is None else set(modes)

    def get_tools(self, mode: Mode) -> list[dict]:
        """Alle für den Modus verfügbaren Tool-Definitionen zurückgeben."""
        mode = as_mode(mode)
        return [self._definitions[name] for name, modes in self._modes.items() if mode in modes]

    def execute(self, name: str, args: Any, mode: Mode) -> str:
        """Tool ausführen. Gibt immer einen String zurück."""
        mode = as_mode(mode)
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except (json.JSONDecodeError, TypeError):
                args = {}
        if not isinstance(args, dict):
            return f"Tool-Argumente müssen ein JSON-Objekt sein: {name}"
        handler = self._handlers.get(name)
        if handler is None:
            return f"Unbekanntes Tool: {name}"
        if mode not in self._modes.get(name, set()):
            return f"Tool nicht im {mode.value}-Modus verfügbar: {name}"
        try:
            return handler(name, args, mode, self._policy)
        except Exception as e:
            return f"Tool-Fehler ({name}): {e}"

    # ------------------------------------------------------------------
    # Eingebauter Handler
    # ------------------------------------------------------------------

    def _builtin_exec(self, name: str, args: dict, mode: Mode, policy: SafetyPolicy) -> str:
        from datetime import datetime
        from pathlib import Path
        import os
        import stat as stat_mod

        if name == "list_directory":
            path = Path(args.get("path") or os.path.expanduser("~")).expanduser()
            if not path.exists():
                return f"Nicht gefunden: {path}"
            if not path.is_dir():
                return f"Kein Verzeichnis: {path}"
            entries = []
            has_more = False
            try:
                for index, entry in enumerate(path.iterdir()):
                    if index >= 200:
                        has_more = True
                        break
                    entries.append(entry)
            except OSError as exc:
                return f"Lesefehler: {exc}"
            entries.sort(key=lambda item: item.name.casefold())
            lines = []
            for entry in entries[:200]:
                suffix = "/" if entry.is_dir() else ""
                if args.get("details"):
                    try:
                        stat = entry.stat()
                        lines.append(f"{entry.name}{suffix}\t{stat.st_size} B")
                    except OSError as exc:
                        lines.append(f"{entry.name}{suffix}\t[Fehler: {exc}]")
                else:
                    lines.append(entry.name + suffix)
            if has_more:
                lines.append("… weitere Einträge")
            return ("\n".join(lines) or "(leer)")[:4000]

        if name == "read_file":
            path = args.get("path", "")
            if not path:
                return "Kein Pfad angegeben"
            try:
                n = max(1, min(int(args.get("lines", 50)), 200))
            except (TypeError, ValueError):
                return "lines muss eine Ganzzahl sein"
            try:
                chunks = []
                with (
                    Path(path).expanduser().open("r", encoding="utf-8", errors="replace") as handle
                ):
                    for index, line in enumerate(handle):
                        if index >= n or sum(len(chunk) for chunk in chunks) >= 4000:
                            break
                        chunks.append(line)
                return ("".join(chunks) or "(leer)")[:4000]
            except (OSError, UnicodeError) as exc:
                return f"Lesefehler: {exc}"

        if name == "search_text":
            pat = args.get("pattern", "")
            if not pat:
                return "Kein Suchmuster angegeben"
            needle = str(pat)
            if len(needle) > 256:
                return "Suchmuster ist zu lang (maximal 256 Zeichen)"
            root = Path(args.get("path", ".")).expanduser()
            if not root.exists():
                return f"Nicht gefunden: {root}"
            if root.is_file():
                candidates = [root]
            elif args.get("recursive", True):

                def walk_candidates():
                    visited_directories = 0
                    for directory, subdirs, files in os.walk(root, followlinks=False):
                        visited_directories += 1
                        if visited_directories > 500:
                            break
                        subdirs.sort(key=str.casefold)
                        files.sort(key=str.casefold)
                        for filename in files:
                            yield Path(directory) / filename

                candidates = walk_candidates()
            else:
                candidates = (item for item in root.iterdir() if item.is_file())
            matches = []
            scanned = 0
            for candidate in candidates:
                if scanned >= 500 or len("\n".join(matches)) >= 4000:
                    break
                scanned += 1
                try:
                    if candidate.stat().st_size > 5_000_000:
                        continue
                    with candidate.open("r", encoding="utf-8", errors="replace") as handle:
                        for line_number, line in enumerate(handle, 1):
                            if needle in line[:10_000]:
                                matches.append(f"{candidate}:{line_number}:{line.rstrip()[:500]}")
                                if len(matches) >= 100:
                                    break
                except OSError:
                    continue
            return ("\n".join(matches) or "Keine Treffer")[:4000]

        if name == "system_status":
            import platform

            parts = [f"Platform: {platform.system()} {platform.release()}"]
            try:
                import shutil

                total, used, free = shutil.disk_usage("/")
                parts.append(f"Disk /: {used // (1024**3)} GB used / {total // (1024**3)} GB total")
            except Exception:
                pass
            try:
                load = os.getloadavg()
                parts.append("Load: " + ", ".join(f"{value:.2f}" for value in load))
            except (AttributeError, OSError):
                pass
            return "\n".join(parts)[:4000]

        if name == "get_datetime":
            return datetime.now().strftime("%Y-%m-%d %H:%M:%S (%A)")

        if name == "safe_shell":
            cmd = args.get("command", "")
            if not cmd:
                return "Kein Befehl angegeben"
            if has_shell_metacharacters(cmd):
                return "Befehl blockiert: Shell-Metazeichen sind im Safe-Modus nicht erlaubt"
            argv = policy.safe_argv(cmd)
            if argv is None:
                return "Befehl nicht in der Safe-Liste erlaubt"
            if policy.is_destructive(cmd):
                return "Befehl blockiert (Sicherheit)"
            return run_argv(argv)

        if name == "execute_command":
            if mode != Mode.FULL:
                return "Nur im Full-Modus verfügbar"
            cmd = args.get("command", "")
            t = int(args.get("timeout", CMD_TIMEOUT))
            if policy.is_destructive(cmd):
                return f"Befehl blockiert (Sicherheit): {cmd}"
            return run_shell(cmd, t)

        if name == "read_file_write":
            path = args.get("path", "")
            content = args.get("content", "")
            if not path:
                return "Kein Pfad angegeben"
            if err := policy.check_write_path(path, mode):
                return err
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
            return f"Geschrieben: {path} ({len(content)} Zeichen)"

        if name == "edit_file":
            path = args.get("path", "")
            old_text = args.get("old_text", "")
            new_text = args.get("new_text", "")
            if not path or not old_text:
                return "path und old_text sind erforderlich"
            if err := policy.check_write_path(path, mode):
                return err
            try:
                content = Path(path).read_text(encoding="utf-8")
            except FileNotFoundError:
                return f"Datei nicht gefunden: {path}"
            if old_text not in content:
                return f"Text nicht gefunden in {path}"
            count = content.count(old_text) if args.get("all") else 1
            new_content = (
                content.replace(old_text, new_text)
                if args.get("all")
                else content.replace(old_text, new_text, 1)
            )
            Path(path).write_text(new_content, encoding="utf-8")
            return f"Bearbeitet: {path} ({count} Ersetzung{'en' if count != 1 else ''})"

        if name == "file_info":
            path = args.get("path", "")
            if not path:
                return "Kein Pfad angegeben"
            try:
                st = os.stat(path)
                ftype = "Ordner" if stat_mod.S_ISDIR(st.st_mode) else "Datei"
                size = st.st_size
                if size < 1024:
                    size_str = f"{size} B"
                elif size < 1024 * 1024:
                    size_str = f"{size / 1024:.1f} KB"
                else:
                    size_str = f"{size / 1024 / 1024:.1f} MB"
                mtime = datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                return "\n".join(
                    [
                        f"Typ: {ftype}",
                        f"Pfad: {path}",
                        f"Größe: {size_str}",
                        f"Geändert: {mtime}",
                    ]
                )
            except FileNotFoundError:
                return f"Nicht gefunden: {path}"

        if name == "create_directory":
            path = args.get("path", "")
            if not path:
                return "Kein Pfad angegeben"
            if err := policy.check_write_path(path, mode):
                return err
            Path(path).mkdir(parents=True, exist_ok=True)
            return f"Ordner erstellt: {path}"

        if name == "web_search":
            query = args.get("query", "")
            if not query:
                return "Keine Suchanfrage"
            try:
                max_r = max(1, min(int(args.get("max_results", 5)), 10))
            except (TypeError, ValueError):
                return "max_results muss eine Ganzzahl sein"
            try:
                from duckduckgo_search import DDGS

                results = DDGS().text(query, max_results=max_r)
                if not results:
                    return f"Keine Ergebnisse für: {query}"
                out = []
                for r in results:
                    title = r.get("title", "")
                    href = r.get("href", "")
                    body = r.get("body", "")[:300]
                    out.append(f"**{title}**\n{href}\n{body}")
                return "\n\n".join(out)[:4000]
            except ImportError:
                return "Web-Suche nicht verfügbar (duckduckgo-search nicht installiert)"
            except Exception as e:
                return f"Suchfehler: {e}"

        if name == "web_fetch":
            url = args.get("url", "")
            if not url:
                return "Keine URL angegeben"
            extract = args.get("extract_text", True)
            try:
                max_chars = max(1, min(int(args.get("max_chars", 4000)), 8000))
            except (TypeError, ValueError):
                return "max_chars muss eine Ganzzahl sein"
            try:
                max_bytes = min(_MAX_FETCH_BYTES, max(64_000, max_chars * 4))
                body, ct = _fetch_http_limited(url, max_bytes=max_bytes)
                if "json" in ct:
                    data = json.loads(body.decode("utf-8", errors="replace"))
                    return json.dumps(data, indent=2, ensure_ascii=False)[:max_chars]
                text = body.decode("utf-8", errors="replace")
                if extract and "html" in ct.lower():
                    try:
                        from lxml import html as lxml_html

                        doc = lxml_html.fromstring(text)
                        for el in doc.xpath("//script|//style|//noscript"):
                            el.getparent().remove(el)
                        text = doc.text_content()
                    except Exception:
                        text = re.sub(r"<[^>]+>", "", text)
                    text = re.sub(r"\n{3,}", "\n\n", text).strip()
                return text[:max_chars]
            except Exception as e:
                return f"Fehler beim Abrufen: {e}"

        if name == "weather":
            location = args.get("location", "")
            if not location:
                return "Kein Ort angegeben"
            try:
                encoded = urllib.parse.quote(location)
                url = f"https://wttr.in/{encoded}?format=j1&lang=de"
                body, _ = _fetch_http_limited(url, max_bytes=256_000)
                data = json.loads(body.decode("utf-8", errors="replace"))
                cc = data["current_condition"][0]
                area = data.get("nearest_area", [{}])[0]
                area_name = area.get("areaName", [{}])[0].get("value", location)
                country = area.get("country", [{}])[0].get("value", "")
                desc_list = cc.get("lang_de", [{}])
                desc_text = (
                    desc_list[0].get("value", "")
                    if desc_list
                    else cc.get("weatherDesc", [{}])[0].get("value", "")
                )
                temp = cc.get("temp_C", "?")
                feels = cc.get("FeelsLikeC", "?")
                hum = cc.get("humidity", "?")
                wind = cc.get("windspeedKmph", "?")
                return (
                    f"Wetter in {area_name}, {country}:\n"
                    f"{temp}°C (gefühlt {feels}°C) — {desc_text}\n"
                    f"Wind: {wind} km/h | Luftfeuchtigkeit: {hum}%"
                )
            except Exception as e:
                return f"Wetter-Fehler: {e}"

        return f"Unbekanntes eingebautes Tool: {name}"


# ---------------------------------------------------------------------------
# MCP Tool Provider (Hermes Agent / Model Context Protocol Integration)
# ---------------------------------------------------------------------------


class MCPToolProvider:
    """Universal Model Context Protocol (MCP) Client Tool Provider.

    Ermöglicht das Anbinden beliebiger MCP-Server (via stdio JSON-RPC oder In-Memory)
    und stellt deren Werkzeuge dem ChatRuntime / ToolRegistry als OpenAI-kompatible
    Tools zur Verfügung (inspiriert von Hermes Agent).

    Erfüllt das ToolProvider-Protokoll.

    Beispiel Stdio:
        provider = MCPToolProvider(command=["python", "my_mcp_server.py"])
        provider.start()
        tools = provider.get_tools()
        result = provider.execute("tool_name", {"arg": "val"})
        provider.close()

    Beispiel Integration in bestehende ToolRegistry:
        provider = MCPToolProvider(...)
        provider.start()
        provider.register_into(runtime.tools)
    """

    def __init__(
        self,
        command: list[str] | str | None = None,
        cwd: str | None = None,
        env: dict[str, str] | None = None,
        timeout: float = 30.0,
        policy: SafetyPolicy | None = None,
    ):
        self.command = command
        self.cwd = cwd
        self.env = env
        self.timeout = timeout
        self._policy = policy or default_policy
        self._proc: subprocess.Popen | None = None
        self._tools: dict[str, dict] = {}
        self._mcp_tools: list[dict] = []
        self._custom_handlers: dict[str, Callable] = {}
        self._req_id = 0
        self._lock = threading.Lock()
        self._started = False

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> bool:
        """Startet den Server-Prozess und initialisiert das MCP-Protokoll."""
        if self._started:
            return True

        if not self.command:
            # Kein Befehl angegeben (z.B. manuell befüllter In-Memory Provider)
            self._started = True
            return True

        cmd = self.command
        if isinstance(cmd, str):
            cmd = split_command(cmd)

        merged_env = dict(os.environ)
        if self.env:
            merged_env.update(self.env)
        merged_env["PYTHONIOENCODING"] = "utf-8"

        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                bufsize=1,
                cwd=self.cwd,
                env=merged_env,
            )
        except Exception:
            self._started = False
            return False

        # MCP Lifecycle: initialize -> initialized notification -> tools/list
        try:
            init_resp = self._send_request(
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "201miles-chat", "version": "1.0.0"},
                },
            )
            if not init_resp or "error" in init_resp:
                self.close()
                return False

            self._send_notification("notifications/initialized", {})
            self._refresh_tools()
            self._started = True
            return True
        except Exception:
            self.close()
            return False

    def close(self) -> None:
        """Beendet den MCP-Server-Prozess."""
        self._started = False
        if self._proc:
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except Exception:
                pass
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

    def _send_request(self, method: str, params: dict | None = None) -> dict | None:
        if not self._proc or not self._proc.stdin or not self._proc.stdout:
            return None

        with self._lock:
            self._req_id += 1
            req_id = self._req_id
            payload = {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": method,
                "params": params if params is not None else {},
            }
            try:
                line = json.dumps(payload) + "\n"
                self._proc.stdin.write(line)
                self._proc.stdin.flush()

                resp_line = self._proc.stdout.readline()
                if not resp_line:
                    return None
                return json.loads(resp_line.strip())
            except Exception:
                return None

    def _send_notification(self, method: str, params: dict | None = None) -> None:
        if not self._proc or not self._proc.stdin:
            return

        with self._lock:
            payload = {
                "jsonrpc": "2.0",
                "method": method,
                "params": params if params is not None else {},
            }
            try:
                line = json.dumps(payload) + "\n"
                self._proc.stdin.write(line)
                self._proc.stdin.flush()
            except Exception:
                pass

    def _refresh_tools(self) -> None:
        """Ruft tools/list vom MCP-Server ab und konvertiert in OpenAI-Format."""
        resp = self._send_request("tools/list", {})
        if not resp:
            return
        result = resp.get("result", {})
        tools = result.get("tools", [])
        self._mcp_tools = tools
        self._tools.clear()
        for t in tools:
            name = t.get("name", "")
            if not name:
                continue
            desc = t.get("description", "")
            schema = t.get("inputSchema", {"type": "object", "properties": {}})
            self._tools[name] = {
                "type": "function",
                "function": {
                    "name": name,
                    "description": desc,
                    "parameters": schema,
                },
            }

    def add_tool(
        self,
        name: str,
        description: str,
        parameters: dict | None = None,
        handler: Callable[[str, dict], str] | None = None,
    ) -> None:
        """Fügt manuell ein Tool hinzu (für Tests oder lokale Erweiterungen)."""
        defn = {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": parameters or {"type": "object", "properties": {}},
            },
        }
        self._tools[name] = defn
        if handler:
            self._custom_handlers[name] = handler

    def get_tools(self, mode: Mode = Mode.SAFE) -> list[dict]:
        """Gibt alle verfügbaren Tools im OpenAI-Format zurück."""
        return list(self._tools.values())

    def execute(self, name: str, args: Any, mode: Mode = Mode.SAFE) -> str:
        """Führt ein MCP-Tool aus und gibt das Ergebnis als String zurück."""
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        if not isinstance(args, dict):
            args = {}

        # Lokaler Handler vorhanden?
        if name in self._custom_handlers:
            try:
                return str(self._custom_handlers[name](name, args))
            except Exception as e:
                return f"Tool-Fehler ({name}): {e}"

        if not self.is_running and not self._proc:
            # Fallback wenn Tool registriert aber kein Prozess läuft
            if name in self._tools:
                return f"MCP-Server nicht aktiv für Tool: {name}"
            return f"Unbekanntes MCP-Tool: {name}"

        resp = self._send_request("tools/call", {"name": name, "arguments": args})
        if not resp:
            return f"Fehler: Keine Antwort von MCP-Server für {name}"

        if "error" in resp:
            err = resp["error"]
            err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            return f"MCP-Fehler ({name}): {err_msg}"

        result = resp.get("result", {})
        if isinstance(result, dict):
            content = result.get("content", [])
            if isinstance(content, list):
                texts = [
                    item.get("text", "")
                    for item in content
                    if isinstance(item, dict) and item.get("type") == "text"
                ]
                if texts:
                    return "\n".join(texts)
            if "text" in result:
                return str(result["text"])
        return json.dumps(result, ensure_ascii=False)

    def register_into(
        self,
        registry: ToolRegistry,
        modes: set[Mode] | None = None,
    ) -> list[str]:
        """Registriert alle Werkzeuge dieses Providers in eine gegebene ToolRegistry.

        Returns:
            Liste der registrierten Tool-Namen.
        """
        registered = []
        for name, defn in self._tools.items():
            def handler(n, a, m, p, target_name=name):
                return self.execute(target_name, a, m)

            registry.register(definition=defn, handler=handler, modes=modes)
            registered.append(name)
        return registered
