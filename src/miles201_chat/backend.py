"""
LLM-Backend-Abstraktion für 201miles-chat.

Provenance: extrahiert aus BACH hub/_services/llm/model_backend.py (read-only).
Änderungen: userneutral (keine BACH-Pfade); Factory-Typen erweitert;
  CLIBackend: Windows-Pfade ergänzt (bereits in Quelle vorhanden).
"""

import asyncio
import json
import logging
import os
import re
import signal
import shutil
import subprocess
import sys
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import Any


logger = logging.getLogger(__name__)
KeepAliveValue = str | int | None
KeepAliveResolver = Callable[[], KeepAliveValue]


class ModelBackend(ABC):
    """Abstrakte Basis für LLM-Backends."""

    @abstractmethod
    async def chat(
        self, messages: list, tools: list = None, think: bool = True, model: str = None
    ) -> dict:
        """Chat-Completion mit optionalem Tool-Use.

        Returns:
            {
              'content': str,
              'tool_calls': list | None,
              'raw_message': dict,
            }
        """
        ...

    @abstractmethod
    def list_models(self) -> list[str]:
        """Verfügbare Modelle zurückgeben."""
        ...

    @abstractmethod
    def get_default_model(self) -> str:
        """Standard-Modell zurückgeben."""
        ...

    def tool_response_message(self, content: str, tool_call_id: str = "") -> dict:
        """Erzeugt die korrekte Tool-Response-Nachricht für dieses Backend."""
        return {"role": "tool", "content": str(content)}

    def availability(
        self, model: str | None = None, timeout: float = 1.5
    ) -> tuple[bool, str]:
        """Verfügbarkeit des Backends prüfen (Default: fail-closed fallback True)."""
        return True, "bereit"


class OllamaBackend(ModelBackend):
    """Ollama API Backend für lokale Modelle (Qwen, Llama, Mistral, …)."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        default_model: str = "qwen3.6:35b-mlx",
        keep_alive: str | int | None = None,
        *,
        keep_alive_resolver: KeepAliveResolver | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.default_model = default_model
        # Ollama keep_alive: haelt das Modell nach der Antwort im Speicher
        # (z. B. "10m", 0 = sofort entladen); None = Ollama-Default.
        self.keep_alive = keep_alive
        # Der Host darf die Entscheidung pro Request dynamisch treffen, ohne
        # dass dieses Paket dessen Lock-/Compute-Zustand kennen muss.
        self.keep_alive_resolver = keep_alive_resolver
        self._models_cache: list[str] = []
        self._models_cache_time: float = 0

    def _resolve_keep_alive(self) -> KeepAliveValue:
        """Resolve the per-request Ollama keep-alive value.

        A resolver is synchronous, takes no arguments, and must return the
        same value types accepted by the static ``keep_alive`` option.  Its
        result replaces the static value, including ``None``.  Resolver
        failures and invalid return values fail closed by omitting the
        ``keep_alive`` field from the request; the failure is logged.
        """
        if self.keep_alive_resolver is None:
            return self.keep_alive

        try:
            value = self.keep_alive_resolver()
        except Exception:
            logger.exception("Ollama keep_alive resolver failed; omitting keep_alive")
            return None

        if value is not None and (
            isinstance(value, bool) or not isinstance(value, (str, int))
        ):
            logger.error(
                "Ollama keep_alive resolver returned an invalid value; omitting keep_alive"
            )
            return None
        return value

    async def chat(
        self, messages: list, tools: list = None, think: bool = True, model: str = None
    ) -> dict:
        import httpx

        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
            "stream": False,
            "think": think,
        }
        if tools:
            payload["tools"] = tools
        keep_alive = self._resolve_keep_alive()
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive

        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=180 if think else 120,
            )
            r.raise_for_status()
            resp = r.json()

        msg = resp.get("message", {})
        if not isinstance(msg, dict):
            raise ValueError("Ollama-Antwort enthält keine gültige message")
        return {
            "content": msg.get("content", ""),
            "tool_calls": msg.get("tool_calls"),
            "raw_message": msg,
        }

    def list_models(self) -> list[str]:
        if self._models_cache and (time.time() - self._models_cache_time) < 60:
            return self._models_cache
        import httpx

        try:
            r = httpx.get(f"{self.base_url}/api/tags", timeout=5)
            self._models_cache = [m["name"] for m in r.json().get("models", [])]
            self._models_cache_time = time.time()
        except Exception:
            pass
        return self._models_cache

    def get_default_model(self) -> str:
        return self.default_model

    def tool_response_message(self, content: str, tool_call_id: str = "") -> dict:
        return {"role": "tool", "content": str(content)}


class OpenAIBackend(ModelBackend):
    """OpenAI-kompatibles API Backend (OpenAI, Together, Groq, vLLM, …)."""

    def __init__(
        self,
        base_url: str = "https://api.openai.com/v1",
        api_key: str = "",
        default_model: str = "gpt-4o",
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.default_model = default_model

    async def chat(
        self, messages: list, tools: list = None, think: bool = True, model: str = None
    ) -> dict:
        import httpx

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
        }
        if tools:
            payload["tools"] = tools

        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
                timeout=120,
            )
            r.raise_for_status()
            resp = r.json()

        choices = resp.get("choices", [])
        if not choices:
            raise ValueError("OpenAI-kompatible Antwort enthält keine choices")
        choice = choices[0]
        msg = choice.get("message", {})
        raw_tool_calls = msg.get("tool_calls")

        tool_calls = None
        if raw_tool_calls:
            tool_calls = []
            for tc in raw_tool_calls:
                fn = tc.get("function", {})
                args = fn.get("arguments", "{}")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {}
                tool_calls.append(
                    {
                        "id": tc.get("id", ""),
                        "function": {"name": fn.get("name", ""), "arguments": args},
                    }
                )

        return {
            "content": msg.get("content", "") or "",
            "tool_calls": tool_calls,
            "raw_message": msg,
        }

    def list_models(self) -> list[str]:
        import httpx

        headers: dict[str, str] = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            r = httpx.get(f"{self.base_url}/models", headers=headers, timeout=5)
            return [m["id"] for m in r.json().get("data", [])]
        except Exception:
            return []

    def get_default_model(self) -> str:
        return self.default_model

    def tool_response_message(self, content: str, tool_call_id: str = "") -> dict:
        msg: dict[str, Any] = {"role": "tool", "content": str(content)}
        if tool_call_id:
            msg["tool_call_id"] = tool_call_id
        return msg


class LMStudioBackend(OpenAIBackend):
    """LM Studio API Backend für lokale Modelle via OpenAI-kompatibles API.

    Standardmäßig erreichbar unter http://localhost:1234/v1.
    Unterstützt automatische Modell-Erkennung geladener Modelle über /v1/models.
    """

    def __init__(
        self,
        base_url: str = "http://localhost:1234/v1",
        api_key: str = "lm-studio",
        default_model: str = "auto",
    ):
        super().__init__(
            base_url=base_url,
            api_key=api_key or "lm-studio",
            default_model=default_model,
        )
        self._models_cache: list[str] = []
        self._models_cache_time: float = 0

    def list_models(self) -> list[str]:
        if self._models_cache and (time.time() - self._models_cache_time) < 30:
            return self._models_cache
        import httpx

        headers: dict[str, str] = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            r = httpx.get(f"{self.base_url}/models", headers=headers, timeout=5)
            r.raise_for_status()
            data = r.json().get("data", [])
            models = [
                str(m.get("id") or m.get("model") or m.get("name") or "")
                for m in data
                if isinstance(m, dict)
            ]
            self._models_cache = [m for m in models if m]
            self._models_cache_time = time.time()
        except Exception:
            return self._models_cache or []
        return self._models_cache

    def get_default_model(self) -> str:
        if self.default_model and self.default_model.lower() not in ("auto", "default"):
            return self.default_model
        models = self.list_models()
        if models:
            return models[0]
        return self.default_model or "auto"

    async def chat(
        self, messages: list, tools: list = None, think: bool = True, model: str = None
    ) -> dict:
        target_model = model
        if not target_model:
            target_model = self.get_default_model()
            if target_model.lower() in ("auto", "default", ""):
                target_model = "local-model"
        return await super().chat(
            messages=messages, tools=tools, think=think, model=target_model
        )

    def availability(
        self, model: str | None = None, timeout: float = 1.5
    ) -> tuple[bool, str]:
        """Fail-closed availability check for LM Studio."""
        import httpx

        # Fast non-blocking socket probe on local address when unmocked
        # to prevent Windows WSAConnect 2s+ delays when server is offline
        if getattr(httpx.get, "__module__", "").startswith("httpx"):
            import socket
            from urllib.parse import urlparse

            try:
                parsed = urlparse(self.base_url)
                host = parsed.hostname or "127.0.0.1"
                port = parsed.port or 1234
                if host in ("localhost", "127.0.0.1", "::1"):
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(min(timeout, 0.2))
                    try:
                        sock.connect(("127.0.0.1", port))
                    except Exception:
                        return False, "nicht erreichbar"
                    finally:
                        sock.close()
            except Exception:
                pass

        headers: dict[str, str] = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            r = httpx.get(f"{self.base_url}/models", headers=headers, timeout=timeout)
            r.raise_for_status()
            payload = r.json()
        except httpx.HTTPStatusError as exc:
            code = getattr(exc.response, "status_code", 0)
            if code in {401, 403}:
                return False, "Authentifizierung abgelehnt"
            return False, f"HTTP-Fehler {code}"
        except httpx.HTTPError:
            return False, "nicht erreichbar"
        except Exception:
            return False, "ungültige Antwort"

        raw_models = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(raw_models, list):
            return False, "ungültige Antwort"

        model_ids = {
            str(m.get("id") or m.get("model") or m.get("name") or "")
            for m in raw_models
            if isinstance(m, dict)
        }
        model_ids.discard("")
        if not model_ids:
            return False, "kein Modell in LM Studio geladen"

        target_model = model or self.default_model
        if target_model and target_model.lower() not in ("auto", "default"):
            if target_model not in model_ids:
                return False, f"Modell fehlt: {target_model}"
        return True, "bereit"


class HermesBackend(OpenAIBackend):
    """Nous Hermes API Backend für lokale und Cloud-Modelle (OpenRouter, Together, vLLM, Ollama).

    Unterstützt:
    - Standard OpenAI Function Calling
    - Automatisches Fallback-Parsing für Hermes <tool_call> XML-Tags im Text-Stream
    - Automatisches Extrahieren / Trennen von <thought> bzw. <reasoning> Tags
    - OpenRouter Default-Endpunkt (https://openrouter.ai/api/v1) mit Model nousresearch/hermes-3-llama-3.1-8b
    """

    HERMES_TOOL_REGEX = re.compile(
        r"<tool_call>\s*({.*?})\s*</tool_call>", re.DOTALL
    )
    HERMES_THOUGHT_REGEX = re.compile(
        r"<thought>(.*?)</thought>", re.DOTALL | re.IGNORECASE
    )

    def __init__(
        self,
        base_url: str = "https://openrouter.ai/api/v1",
        api_key: str = "",
        default_model: str = "nousresearch/hermes-3-llama-3.1-8b",
        site_url: str = "https://github.com/open201miles/201miles-chat",
        app_name: str = "201miles Chat",
    ):
        super().__init__(
            base_url=base_url or "https://openrouter.ai/api/v1",
            api_key=api_key
            or os.environ.get("OPENROUTER_API_KEY", "")
            or os.environ.get("HERMES_API_KEY", ""),
            default_model=default_model or "nousresearch/hermes-3-llama-3.1-8b",
        )
        self.site_url = site_url
        self.app_name = app_name

    def _get_headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if "openrouter.ai" in self.base_url:
            headers["HTTP-Referer"] = self.site_url
            headers["X-Title"] = self.app_name
        return headers

    async def chat(
        self, messages: list, tools: list = None, think: bool = True, model: str = None
    ) -> dict:
        import httpx

        headers = self._get_headers()
        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "messages": messages,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=120,
            )
            r.raise_for_status()
            data = r.json()

        choice = data.get("choices", [{}])[0]
        msg = choice.get("message", {})
        raw_content = msg.get("content", "") or ""

        tool_calls = []
        # 1. Native OpenAI-style tool calls
        if "tool_calls" in msg and msg["tool_calls"]:
            for tc in msg["tool_calls"]:
                fn = tc.get("function", {})
                args = fn.get("arguments", "{}")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        pass
                tool_calls.append(
                    {
                        "id": tc.get("id", ""),
                        "function": {"name": fn.get("name", ""), "arguments": args},
                    }
                )

        # 2. Hermes XML <tool_call> fallback
        # Wenn kein natives tool_calls zurueckkam, aber <tool_call>{...}</tool_call> im Text vorkommt
        cleaned_content = raw_content
        if not tool_calls and "<tool_call>" in raw_content:
            matches = self.HERMES_TOOL_REGEX.findall(raw_content)
            for idx, raw_json in enumerate(matches):
                try:
                    parsed = json.loads(raw_json)
                    fn_name = parsed.get("name", "")
                    fn_args = parsed.get("arguments", {})
                    if fn_name:
                        tool_calls.append(
                            {
                                "id": f"hermes_call_{idx}_{int(time.time())}",
                                "function": {"name": fn_name, "arguments": fn_args},
                            }
                        )
                except Exception:
                    pass
            cleaned_content = self.HERMES_TOOL_REGEX.sub("", cleaned_content).strip()

        # 3. Hermes <thought> Tag Handling
        thought_content = ""
        thought_match = self.HERMES_THOUGHT_REGEX.search(cleaned_content)
        if thought_match:
            thought_content = thought_match.group(1).strip()
            if not think:
                cleaned_content = self.HERMES_THOUGHT_REGEX.sub("", cleaned_content).strip()

        res_msg = dict(msg)
        if thought_content:
            res_msg["thought"] = thought_content

        return {
            "content": cleaned_content,
            "tool_calls": tool_calls or None,
            "raw_message": res_msg,
        }

    def availability(
        self, model: str | None = None, timeout: float = 1.5
    ) -> tuple[bool, str]:
        """Verfügbarkeitsprüfung für Hermes Endpoint."""
        import httpx

        if getattr(httpx.get, "__module__", "").startswith("httpx"):
            import socket
            from urllib.parse import urlparse

            try:
                parsed = urlparse(self.base_url)
                host = parsed.hostname or "127.0.0.1"
                port = parsed.port or (443 if parsed.scheme == "https" else 80)
                if host in ("localhost", "127.0.0.1", "::1"):
                    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    sock.settimeout(min(timeout, 0.2))
                    try:
                        sock.connect(("127.0.0.1", port))
                    except Exception:
                        return False, "nicht erreichbar"
                    finally:
                        sock.close()
            except Exception:
                pass

        headers = self._get_headers()
        try:
            r = httpx.get(f"{self.base_url}/models", headers=headers, timeout=timeout)
            r.raise_for_status()
            return True, "bereit"
        except httpx.HTTPStatusError as exc:
            code = getattr(exc.response, "status_code", 0)
            if code in {401, 403}:
                return False, "Authentifizierung abgelehnt"
            return False, f"HTTP-Fehler {code}"
        except httpx.HTTPError:
            return False, "nicht erreichbar"
        except Exception:
            return False, "ungültige Antwort"


class AnthropicBackend(ModelBackend):
    """Anthropic Claude API Backend."""

    def __init__(self, api_key: str = "", default_model: str = "claude-sonnet-4-6"):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.default_model = default_model
        self.base_url = "https://api.anthropic.com/v1"

    async def chat(
        self, messages: list, tools: list = None, think: bool = True, model: str = None
    ) -> dict:
        import httpx

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        system_parts = []
        chat_msgs = []
        for m in messages:
            if m.get("role") == "system":
                content = m.get("content", "")
                if content:
                    system_parts.append(str(content))
            else:
                chat_msgs.append({"role": m["role"], "content": m.get("content", "")})

        payload: dict[str, Any] = {
            "model": model or self.default_model,
            "max_tokens": 4096,
            "messages": chat_msgs,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if tools:
            anthropic_tools = []
            for t in tools:
                fn = t.get("function", {})
                anthropic_tools.append(
                    {
                        "name": fn["name"],
                        "description": fn.get("description", ""),
                        "input_schema": fn.get("parameters", {"type": "object", "properties": {}}),
                    }
                )
            payload["tools"] = anthropic_tools

        async with httpx.AsyncClient() as client:
            r = await client.post(
                f"{self.base_url}/messages",
                json=payload,
                headers=headers,
                timeout=120,
            )
            r.raise_for_status()
            resp = r.json()

        content_blocks = resp.get("content", [])
        text_parts = []
        tool_calls = []
        for block in content_blocks:
            if block.get("type") == "text":
                text_parts.append(block.get("text", ""))
            elif block.get("type") == "tool_use":
                tool_calls.append(
                    {
                        "id": block.get("id", ""),
                        "function": {
                            "name": block["name"],
                            "arguments": block.get("input", {}),
                        },
                    }
                )

        return {
            "content": "\n".join(text_parts),
            "tool_calls": tool_calls if tool_calls else None,
            "raw_message": {"role": "assistant", "content": content_blocks},
        }

    def list_models(self) -> list[str]:
        return [self.default_model]

    def get_default_model(self) -> str:
        return self.default_model

    def tool_response_message(self, content: str, tool_call_id: str = "") -> dict:
        return {
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": tool_call_id, "content": str(content)}
            ],
        }


class CLIBackend(ModelBackend):
    """Backend für CLI-basierte Agenten (Claude Code, Codex).

    Die CLI verwaltet ihre eigenen Tools — kein externer Tool-Loop nötig.
    Provenance: BACH hub/_services/llm/model_backend.py CLIBackend.
    """

    manages_own_tools = True

    KNOWN_CLIS = {
        "claude": {
            "cmd_template": ["{path}", "-p", "--output-format", "text", "--model", "{model}"],
            "models": ["sonnet", "opus", "haiku", "claude-sonnet-4-6", "claude-opus-4-8"],
            "search_names": ["claude", "claude.exe", "claude.cmd"],
        },
        "codex": {
            "cmd_template": [
                "{path}",
                "-a",
                "never",
                "-s",
                "{sandbox}",
                "exec",
                "--skip-git-repo-check",
                "--ephemeral",
                "--color",
                "never",
                "--model",
                "{model}",
                "-",
            ],
            "models": ["gpt-4o", "o4-mini", "o3"],
            "search_names": ["codex", "codex.exe", "codex.cmd"],
        },
    }

    def __init__(
        self,
        cli_name: str = "claude",
        cli_path: str = "",
        default_model: str = "",
        cwd: str = "",
        permission_mode: str = "restricted",
        allowed_tools: str = "Read,Grep,Glob",
        max_turns: int = 30,
        timeout: int = 0,
    ):
        self.cli_name = cli_name
        self.cli_path = cli_path or self._find_cli(cli_name)
        preset = self.KNOWN_CLIS.get(cli_name, self.KNOWN_CLIS["claude"])
        self.default_model = default_model or (
            preset["models"][0] if preset["models"] else "sonnet"
        )
        self.cwd = cwd or str(Path.home())
        if permission_mode not in {"restricted", "full"}:
            raise ValueError("permission_mode muss 'restricted' oder 'full' sein")
        self.permission_mode = permission_mode
        requested_tools = {item.strip() for item in allowed_tools.split(",") if item.strip()}
        safe_tools = {"Read", "Grep", "Glob"}
        if permission_mode == "restricted" and not requested_tools <= safe_tools:
            unsafe = ", ".join(sorted(requested_tools - safe_tools))
            raise ValueError(f"Restricted CLIBackend enthält nicht-lesende Tools: {unsafe}")
        self.allowed_tools = ",".join(sorted(requested_tools))
        self.max_turns = max_turns
        self.timeout = timeout

    def _find_cli(self, cli_name: str) -> str:
        preset = self.KNOWN_CLIS.get(cli_name, {})
        for name in preset.get("search_names", [cli_name]):
            found = shutil.which(name)
            if found:
                return found
        candidates = []
        if sys.platform == "win32":
            appdata = os.environ.get("APPDATA", "")
            if appdata:
                candidates.append(str(Path(appdata) / "npm" / f"{cli_name}.cmd"))
            localappdata = os.environ.get("LOCALAPPDATA", "")
            if localappdata:
                for p in Path(localappdata).glob(
                    f"Microsoft/WinGet/Packages/Anthropic*/**/{cli_name}.exe"
                ):
                    candidates.append(str(p))
        else:
            candidates.extend(
                [
                    f"/usr/local/bin/{cli_name}",
                    str(Path.home() / ".local" / "bin" / cli_name),
                ]
            )
        for c in candidates:
            if Path(c).exists():
                return c
        return cli_name

    async def chat(
        self, messages: list, tools: list = None, think: bool = True, model: str = None
    ) -> dict:
        prompt = self._messages_to_prompt(messages)
        response = await self._run_cli(prompt, model=model)
        return {
            "content": response,
            "tool_calls": None,
            "raw_message": {"content": response},
        }

    def _messages_to_prompt(self, messages: list) -> str:
        parts = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            if not content:
                continue
            if role == "system":
                parts.append(f"[System]\n{content}")
            elif role == "user":
                parts.append(content)
            elif role == "assistant":
                parts.append(f"[Vorherige Antwort]\n{content}")
        return "\n\n".join(parts)

    async def _run_cli(self, prompt: str, model: str = None) -> str:
        model = model or self.default_model
        cmd = self._build_command(model)

        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        # Windows: hide the console and create a process group. POSIX uses a
        # fresh session in `_run_subprocess`, so a timeout can stop descendants.
        creation_flags = (0x08000000 | 0x00000200) if sys.platform == "win32" else 0

        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self._run_subprocess(cmd, prompt, env, creation_flags),
        )
        return response

    def _build_command(self, model: str) -> list[str]:
        """Build one fresh, non-interactive CLI invocation.

        ChatRuntime already sends the complete conversation.  Reusing a CLI's
        global ``--continue`` session would mix independent ``chat_id`` values.
        """
        preset = self.KNOWN_CLIS.get(self.cli_name, self.KNOWN_CLIS["claude"])
        sandbox = "danger-full-access" if self.permission_mode == "full" else "read-only"
        cmd = [
            part.replace("{path}", self.cli_path)
            .replace("{model}", model)
            .replace("{sandbox}", sandbox)
            for part in preset["cmd_template"]
        ]
        if self.max_turns > 0 and self.cli_name == "claude":
            cmd += ["--max-turns", str(self.max_turns)]
        if self.cli_name == "claude":
            if self.permission_mode == "full":
                cmd.append("--dangerously-skip-permissions")
            else:
                cmd += ["--allowedTools", self.allowed_tools]
        return cmd

    def _run_subprocess(self, cmd: list, prompt: str, env: dict, creation_flags: int) -> str:
        try:
            timeout = self.timeout if self.timeout > 0 else 300
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                cwd=self.cwd,
                creationflags=creation_flags,
                start_new_session=(sys.platform != "win32"),
            )
            stdout = bytearray()
            stderr = bytearray()
            readers = [
                threading.Thread(
                    target=self._read_bounded_pipe,
                    args=(proc.stdout, stdout, 1_000_001),
                    daemon=True,
                ),
                threading.Thread(
                    target=self._read_bounded_pipe,
                    args=(proc.stderr, stderr, 4_001),
                    daemon=True,
                ),
            ]
            writer = threading.Thread(
                target=self._write_stdin,
                args=(proc.stdin, prompt.encode("utf-8")),
                daemon=True,
            )
            for thread in [*readers, writer]:
                thread.start()
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self._terminate_process_tree(proc)
                return f"Fehler: Timeout nach {timeout}s"
            finally:
                for thread in [writer, *readers]:
                    thread.join(timeout=2)
                for pipe in (proc.stdin, proc.stdout, proc.stderr):
                    try:
                        pipe.close()
                    except (AttributeError, OSError, ValueError):
                        pass
            stdout = bytes(stdout)
            stderr = bytes(stderr)
            result = stdout[:1_000_000].decode("utf-8", errors="replace").strip()
            error_text = stderr[:4_000].decode("utf-8", errors="replace").strip()
            if proc.returncode != 0:
                detail = result or error_text or "keine Fehlerausgabe"
                return f"Fehler: CLI exit {proc.returncode}. {detail}"
            return result or "(keine Antwort)"

        except FileNotFoundError:
            return f"Fehler: CLI '{cmd[0]}' nicht gefunden. Installieren?"
        except subprocess.TimeoutExpired:
            self._terminate_process_tree(proc)
            return "Fehler: Timeout"
        except Exception as e:
            return f"Fehler: {e}"

    @staticmethod
    def _read_bounded_pipe(pipe, buffer: bytearray, limit: int) -> None:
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

    @staticmethod
    def _write_stdin(pipe, content: bytes) -> None:
        if pipe is None:
            return
        try:
            pipe.write(content)
            pipe.flush()
        except (BrokenPipeError, OSError, ValueError):
            pass
        finally:
            try:
                pipe.close()
            except (OSError, ValueError):
                pass

    @staticmethod
    def _terminate_process_tree(proc) -> None:
        """Best-effort termination of a timed-out CLI and its descendants."""
        terminated = False
        pid = getattr(proc, "pid", None)
        if pid:
            try:
                if sys.platform == "win32":
                    taskkill = (
                        Path(os.environ.get("SystemRoot", r"C:\Windows"))
                        / "System32"
                        / "taskkill.exe"
                    )
                    if taskkill.is_file():
                        result = subprocess.run(
                            [str(taskkill), "/PID", str(int(pid)), "/T", "/F"],
                            shell=False,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=10,
                            check=False,
                        )
                        terminated = result.returncode == 0
                else:
                    os.killpg(int(pid), signal.SIGKILL)
                    terminated = True
            except (OSError, ValueError, subprocess.SubprocessError):
                terminated = False
        if not terminated:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass

    def list_models(self) -> list[str]:
        preset = self.KNOWN_CLIS.get(self.cli_name, {})
        return preset.get("models", [self.default_model])

    def get_default_model(self) -> str:
        return self.default_model

    def reset_session(self):
        """Compatibility no-op; invocations are deliberately stateless."""


def create_backend(
    config: dict,
    *,
    keep_alive_resolver: KeepAliveResolver | None = None,
) -> ModelBackend:
    """Factory: Backend aus Config-Dict erzeugen.

    Unterstützte Typen: ``ollama`` (Default), ``openai``, ``anthropic``,
    ``claude-cli``, ``codex-cli``.

    ``keep_alive_resolver`` ist ein optionaler, synchroner, parameterloser
    Host-Callback ausschließlich für Ollama. Er wird pro Chat-Request
    ausgewertet und liefert ``str``, ``int`` oder ``None``. ``None`` sowie
    Callback-Fehler lassen das Feld weg (fail-closed); ohne Callback bleibt
    das bisherige statische ``keep_alive``-Verhalten unverändert.

    Beispiel::

        backend = create_backend({
            'type': 'ollama',
            'base_url': 'http://localhost:11434',
            'default_model': 'qwen3.6:35b-mlx',
        })
    """
    backend_type = config.get("type", "ollama").lower()

    if backend_type == "ollama":
        return OllamaBackend(
            base_url=config.get("base_url", "http://localhost:11434"),
            default_model=config.get("default_model", "qwen3.6:35b-mlx"),
            keep_alive=config.get("keep_alive"),
            keep_alive_resolver=keep_alive_resolver,
        )
    if backend_type in ("lmstudio", "lm-studio", "lm_studio"):
        return LMStudioBackend(
            base_url=config.get("base_url", "http://localhost:1234/v1"),
            api_key=config.get("api_key", "lm-studio"),
            default_model=config.get("default_model", "auto"),
        )
    if backend_type in ("hermes", "hermes-agent", "nous-hermes", "openrouter"):
        return HermesBackend(
            base_url=config.get("base_url", "https://openrouter.ai/api/v1"),
            api_key=config.get("api_key", ""),
            default_model=config.get("default_model", "nousresearch/hermes-3-llama-3.1-8b"),
        )
    if backend_type in ("openai", "openai_compat", "openai-api"):
        return OpenAIBackend(
            base_url=config.get("base_url", "https://api.openai.com/v1"),
            api_key=config.get("api_key", ""),
            default_model=config.get("default_model", "gpt-4o"),
        )
    if backend_type in ("anthropic", "claude-api"):
        return AnthropicBackend(
            api_key=config.get("api_key", ""),
            default_model=config.get("default_model", "claude-sonnet-4-6"),
        )
    if backend_type in ("claude", "claude-cli"):
        return CLIBackend(
            cli_name="claude",
            cli_path=config.get("cli_path", ""),
            default_model=config.get("default_model", "sonnet"),
            cwd=config.get("cwd", ""),
            permission_mode=config.get("permission_mode", "restricted"),
            allowed_tools=config.get("allowed_tools", "Read,Grep,Glob"),
            max_turns=int(config.get("max_turns", 30)),
            timeout=int(config.get("timeout", 0)),
        )
    if backend_type in ("codex", "codex-cli"):
        return CLIBackend(
            cli_name="codex",
            cli_path=config.get("cli_path", ""),
            default_model=config.get("default_model", "o4-mini"),
            cwd=config.get("cwd", ""),
            permission_mode=config.get("permission_mode", "restricted"),
            timeout=int(config.get("timeout", 0)),
        )
    raise ValueError(f"Unbekannter Backend-Typ: {backend_type!r}")
