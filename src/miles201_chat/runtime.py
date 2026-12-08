"""
ChatRuntime — Kernlogik für interaktive Chat-Sessions.

Provenance: extrahiert aus BACH hub/_services/chat/chat_runtime.py (read-only).
Änderungen:
  - bach_app / BACH-spezifische Importe entfernt.
  - Store-Protocol injizierbar (SQLiteChatStore als Default).
  - ToolRegistry injizierbar (ToolRegistry als Default).
  - memory_fn / injector als optionale Callbacks erhalten (rückwärtskompatibel).
  - SafetyPolicy injizierbar.
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from enum import StrEnum
from typing import Callable

from miles201_chat.backend import ModelBackend
from miles201_chat.security import Mode, SafetyPolicy, as_mode, default_policy
from miles201_chat.store import ChatStore, SQLiteChatStore
from miles201_chat.tools import ToolProvider, ToolRegistry

log = logging.getLogger("miles201.chat")


class RunStatus(StrEnum):
    COMPLETED = "completed"
    BACKEND_ERROR = "backend_error"
    TOOL_ERROR = "tool_error"
    POLICY_ERROR = "policy_error"
    INPUT_LIMIT = "input_limit"
    TOOL_LIMIT = "tool_limit"
    AUTO_LIMIT = "auto_limit"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class RunResult:
    """Transport/runtime outcome, not an assessment of the model's work."""

    answer: str
    status: RunStatus = RunStatus.UNKNOWN

    @property
    def ok(self) -> bool:
        return self.status == RunStatus.COMPLETED


class ChatSession:
    """Laufzeit-State für eine einzelne Chat-Session (in-memory)."""

    def __init__(self):
        self.messages: list[dict] = []
        self.think: bool = True
        self._mode: Mode = Mode.SAFE
        self.model: str = ""
        self.current_tool: str = ""
        self.tool_round: int = 0
        self.last_tools: list[str] = []
        self.last_active: float = 0.0

    @property
    def mode(self) -> Mode:
        return self._mode

    @mode.setter
    def mode(self, value) -> None:
        """Accept ``Mode`` as well as the plain ``"safe"``/``"full"`` strings."""
        self._mode = as_mode(value)


class ChatRuntime:
    """Backend-unabhängige Chat-Runtime mit Tool-Use-Loop.

    Beispiel::

        from miles201_chat import ChatRuntime, OllamaBackend

        backend = OllamaBackend()
        runtime = ChatRuntime(backend, system_prompt="Du bist ein Assistent.")
        answer = await runtime.process("Hallo!", chat_id="user123")
    """

    MAX_CONTEXT_CHARS = 24_000
    MAX_MESSAGE_CHARS = 16_000
    MAX_CHAT_ID_CHARS = 256
    SUMMARIZE_THRESHOLD = 16_000
    MAX_MESSAGES = 40
    MAX_TOOL_CALLS_PER_ROUND = 16

    # Loop-Mode: Der Tool-Loop endet normalerweise, sobald das Modell eine
    # Antwort ohne Werkzeugaufruf schickt - es fragt dann zurück, statt
    # weiterzuarbeiten. Mit auto_continue > 0 wird stattdessen nachgeschoben.
    AUTO_NUDGE = (
        "Weiter. Frage nicht nach und warte nicht auf Bestätigung - du arbeitest "
        "autonom. Erledige den nächsten offenen Punkt direkt. Erst wenn die Aufgabe "
        "vollständig erledigt ist, antworte mit dem Wort FERTIG."
    )
    GOAL_CHECK = (
        "Bevor du fertig bist, prüfe streng gegen dieses Ziel:\n{goal}\n\n"
        "Gehe jeden Punkt einzeln durch und prüfe nach, ob er wirklich umgesetzt ist - "
        "sieh im Ergebnis nach, verlasse dich nicht auf deine Erinnerung. Fehlt etwas, "
        "erledige es jetzt. Ist wirklich alles erfüllt, antworte nur mit FERTIG."
    )
    DONE_WORD = "FERTIG"

    def __init__(
        self,
        backend: ModelBackend,
        system_prompt: str = "",
        store: ChatStore = None,
        registry: ToolProvider = None,
        policy: SafetyPolicy = None,
        memory_fn: Callable = None,
        injector=None,
        max_tool_rounds: int = 12,
        max_sessions: int = 1024,
        auto_continue: int = 0,
        goal: str = "",
        *,
        tool_dispatcher: Callable | None = None,
    ):
        if tool_dispatcher is not None and not callable(tool_dispatcher):
            raise TypeError("tool_dispatcher muss ein expliziter asynchroner Aufrufer sein")
        self._tool_dispatcher = tool_dispatcher
        self.backend = backend
        self.base_system = system_prompt
        self.store: ChatStore = store or SQLiteChatStore(":memory:")
        self.policy: SafetyPolicy = policy or default_policy
        self.registry: ToolProvider = registry or ToolRegistry(self.policy)
        if policy is not None and registry is not None and hasattr(self.registry, "policy"):
            self.registry.policy = self.policy
        self.memory = memory_fn
        self.injector = injector
        self.max_tool_rounds = max(0, int(max_tool_rounds))
        self.max_sessions = max(1, int(max_sessions))
        # 0 = aus: Verhalten wie ohne Loop-Mode
        self.auto_continue = max(0, int(auto_continue))
        self.goal = str(goal or "")

        # In-memory Session-State (ergänzt den persistierten Store)
        self._sessions: dict[str, ChatSession] = {}
        self._session_locks: dict[str, asyncio.Lock] = {}

    # ------------------------------------------------------------------
    # Session-Verwaltung
    # ------------------------------------------------------------------

    def get_session(self, chat_id: str) -> ChatSession:
        self._validate_chat_id(chat_id)
        if chat_id not in self._sessions:
            self._evict_inactive_session()
            s = ChatSession()
            s.model = self.backend.get_default_model()
            self._sessions[chat_id] = s
            # Verlauf aus Store laden
            stored = self.store.load(chat_id)
            s.messages = stored
        return self._sessions[chat_id]

    def _validate_chat_id(self, chat_id: str) -> None:
        if not isinstance(chat_id, str) or not chat_id:
            raise ValueError("chat_id muss eine nicht-leere Zeichenkette sein")
        if len(chat_id) > self.MAX_CHAT_ID_CHARS:
            raise ValueError(f"chat_id ist zu lang (maximal {self.MAX_CHAT_ID_CHARS} Zeichen)")

    def _evict_inactive_session(self) -> None:
        if len(self._sessions) < self.max_sessions:
            return
        candidates = [
            (chat_id, session)
            for chat_id, session in self._sessions.items()
            if (
                self._session_locks.get(chat_id) is None
                or not self._session_locks[chat_id].locked()
            )
        ]
        if not candidates:
            raise RuntimeError("Alle In-Memory-Sessions sind derzeit aktiv")
        chat_id, _ = min(candidates, key=lambda item: item[1].last_active)
        self._sessions.pop(chat_id, None)
        self._session_locks.pop(chat_id, None)

    def clear_session(self, chat_id: str) -> None:
        lock = self._session_locks.get(chat_id)
        if lock is not None and lock.locked():
            raise RuntimeError("Session kann während einer laufenden Antwort nicht gelöscht werden")
        self._sessions.pop(chat_id, None)
        self.store.clear(chat_id)
        self._session_locks.pop(chat_id, None)

    # ------------------------------------------------------------------
    # System-Prompt
    # ------------------------------------------------------------------

    def build_system_prompt(self, session: ChatSession) -> str:
        available_tools = self.registry.get_tools(session.mode)
        tool_names = ", ".join(t["function"]["name"] for t in available_tools)
        caps = f"""
Du hast Zugriff auf Werkzeuge (Tools), die du bei Bedarf aufrufen kannst.

Verfügbare Tools ({session.mode.value}-Modus): {tool_names}

REGELN:
- Nutze Tools aktiv, wenn der User nach Informationen fragt.
- Nutze web_search für aktuelle Informationen.
- Nutze safe_shell nur für die dort freigegebenen lesenden Systembefehle.
- Antworte präzise und zeige Tool-Ergebnisse klar an.
"""
        s = (self.base_system + "\n\n" + caps).strip()
        s += (
            f"\n[Modus={session.mode.value}, "
            f"Denken={'AN' if session.think else 'AUS'}, "
            f"Modell={session.model}]"
        )
        return s

    # ------------------------------------------------------------------
    # Haupteingang
    # ------------------------------------------------------------------

    async def process(self, text: str, chat_id: str) -> str:
        """User-Nachricht verarbeiten, Antwort zurückgeben."""
        return (await self.process_result(text, chat_id)).answer

    async def process_result(self, text: str, chat_id: str) -> RunResult:
        """Process a turn with a structured outcome; ``process`` stays string-based."""
        self._validate_chat_id(chat_id)
        if not isinstance(text, str):
            raise TypeError("text muss eine Zeichenkette sein")
        if len(text) > self.MAX_MESSAGE_CHARS:
            return RunResult(
                f"Eingabe zu lang: maximal {self.MAX_MESSAGE_CHARS} Zeichen pro Nachricht",
                RunStatus.INPUT_LIMIT,
            )
        lock = self._session_locks.setdefault(chat_id, asyncio.Lock())
        async with lock:
            return await self._process_locked(text, chat_id)

    async def _process_locked(self, text: str, chat_id: str) -> RunResult:
        """Process one turn while preserving per-chat message ordering."""
        session = self.get_session(chat_id)
        session.last_active = time.time()

        session.messages.append({"role": "user", "content": text})
        self.store.append(chat_id, "user", text)

        if self._full_cli_forbidden(session):
            answer = "Backend-Fehler: Full-CLI-Zugriff ist im Safe-Modus nicht erlaubt"
            session.messages.append({"role": "assistant", "content": answer})
            self.store.append(chat_id, "assistant", answer)
            return RunResult(answer, RunStatus.POLICY_ERROR)

        # Kontext-Komprimierung bei Überlauf
        total = sum(len(m.get("content", "")) for m in session.messages)
        if total > self.SUMMARIZE_THRESHOLD or len(session.messages) > self.MAX_MESSAGES:
            await self._summarize(session, chat_id)

        sys_prompt = self.build_system_prompt(session)
        if extra := self._get_extra_context(text):
            sys_prompt += f"\n\n--- Kontext ---\n{extra}"

        message_budget = max(1_000, self.MAX_CONTEXT_CHARS - len(sys_prompt))
        bounded_history = self._bounded_messages(session.messages, message_budget)
        msgs = [{"role": "system", "content": sys_prompt}] + bounded_history

        if getattr(self.backend, "manages_own_tools", False):
            try:
                result = await self.backend.chat(msgs, think=session.think, model=session.model)
                outcome = RunResult(self._content_text(result.get("content")), RunStatus.COMPLETED)
            except Exception as e:
                outcome = RunResult(f"Backend-Fehler: {e}", RunStatus.BACKEND_ERROR)
        else:
            tools = self.registry.get_tools(session.mode) if self.max_tool_rounds > 0 else []
            outcome = await self._tool_loop(msgs, session, tools)

        answer = outcome.answer
        session.messages.append({"role": "assistant", "content": answer})
        self.store.append(chat_id, "assistant", answer)
        return outcome

    @staticmethod
    def _content_text(content) -> str:
        if content is None:
            return "(keine Antwort)"
        if isinstance(content, str):
            return content or "(keine Antwort)"
        return str(content)

    def _full_cli_forbidden(self, session: ChatSession) -> bool:
        """True when a Safe session must not call a Full CLI backend at all."""
        return (
            getattr(self.backend, "manages_own_tools", False)
            and session.mode != Mode.FULL
            and getattr(self.backend, "permission_mode", "restricted") == "full"
        )

    # ------------------------------------------------------------------
    # Tool-Use-Loop
    # ------------------------------------------------------------------

    async def _tool_loop(self, msgs: list, session: ChatSession, tools: list) -> RunResult:
        round_num = 0
        auto_used = 0
        goal_checked = False
        session.tool_round = 0
        session.last_tools = []
        result: dict = {}

        while True:
            try:
                result = await self.backend.chat(
                    msgs,
                    tools=tools,
                    think=session.think,
                    model=session.model,
                )
            except Exception as e:
                session.current_tool = ""
                return RunResult(f"Backend-Fehler: {e}", RunStatus.BACKEND_ERROR)

            tool_calls = result.get("tool_calls")
            if not tool_calls:
                content = self._content_text(result.get("content"))
                nxt, goal_checked = self._auto_next(content, auto_used, goal_checked)
                if nxt is not None:
                    auto_used += 1
                    log.info("Auto-Continue [%d/%d]", auto_used, self.auto_continue)
                    msgs.append({"role": "assistant", "content": content})
                    msgs.append({"role": "user", "content": nxt})
                    continue
                session.current_tool = ""
                exhausted = self.auto_continue > 0 and not (
                    self._is_done(content) and (goal_checked or not self.goal)
                )
                return RunResult(content, RunStatus.AUTO_LIMIT if exhausted else RunStatus.COMPLETED)

            if round_num >= self.max_tool_rounds:
                session.current_tool = ""
                content = result.get("content")
                return RunResult(
                    self._content_text(content) if content else "(Max Tool-Runden erreicht)",
                    RunStatus.TOOL_LIMIT,
                )
            if len(tool_calls) > self.MAX_TOOL_CALLS_PER_ROUND:
                session.current_tool = ""
                return RunResult("(Zu viele Tool-Aufrufe in einer Runde)", RunStatus.TOOL_LIMIT)

            raw_msg = result.get("raw_message", {})
            if raw_msg:
                msgs.append(raw_msg)

            round_num += 1
            session.tool_round = round_num

            for i, tc in enumerate(tool_calls):
                fn = tc.get("function", {})
                t_name = fn.get("name", "")
                t_args = fn.get("arguments", {})
                session.current_tool = t_name
                if t_name and t_name not in session.last_tools:
                    session.last_tools = (session.last_tools + [t_name])[-5:]

                log.info(
                    "Tool [%d]: %s(%s)",
                    round_num,
                    t_name,
                    str(t_args)[:200],
                )
                try:
                    if self._tool_dispatcher is None:
                        t_result = await asyncio.to_thread(
                            self.registry.execute, t_name, t_args, session.mode
                        )
                    else:
                        t_result = await self._tool_dispatcher(
                            self.registry, t_name, t_args, session.mode
                        )
                except Exception as e:
                    session.current_tool = ""
                    return RunResult(f"Tool-Fehler: {e}", RunStatus.TOOL_ERROR)

                tool_call_id = tc.get("id", "")
                if not tool_call_id and hasattr(self.backend, "_last_tool_call_ids"):
                    ids = self.backend._last_tool_call_ids
                    if i < len(ids):
                        tool_call_id = ids[i]

                msgs.append(self.backend.tool_response_message(str(t_result), tool_call_id))

    def _auto_next(self, content: str, used: int, goal_checked: bool):
        """Nächste Nachricht im Loop-Mode, oder None wenn Schluss ist.

        Gibt (nachricht, goal_checked) zurück. Ohne auto_continue immer
        (None, goal_checked) - dann verhält sich der Loop wie ohne Loop-Mode.
        Der Zustand wird bewusst durchgereicht statt am Objekt gehalten:
        mehrere Sessions koennen parallel laufen.
        """
        if self.auto_continue <= 0 or used >= self.auto_continue:
            return None, goal_checked
        fertig = self._is_done(content)
        if fertig:
            # Genau einmal streng gegen das Ziel gegenprüfen, dann ist Schluss.
            if goal_checked or not self.goal:
                return None, goal_checked
            return self.GOAL_CHECK.format(goal=self.goal), True
        return self.AUTO_NUDGE, goal_checked

    @classmethod
    def _is_done(cls, content: str) -> bool:
        """Only an explicit standalone acknowledgement ends unattended work."""
        return (content or "").strip().upper() in {
            cls.DONE_WORD, cls.DONE_WORD + ".", cls.DONE_WORD + "!",
        }

    # ------------------------------------------------------------------
    # Kontext-Komprimierung
    # ------------------------------------------------------------------

    async def _summarize(self, session: ChatSession, chat_id: str) -> None:
        if self._full_cli_forbidden(session):
            return
        if len(session.messages) < 6:
            return
        old = session.messages[:-4]
        recent = self._bounded_messages(session.messages[-4:], self.MAX_CONTEXT_CHARS - 1_000)

        old_text = "\n".join(
            f"{'User' if m['role'] == 'user' else 'Assistent'}: {m.get('content', '')[:300]}"
            for m in old
            if m.get("role") in ("user", "assistant")
        )

        prompt = [
            {
                "role": "system",
                "content": "Fasse den Gesprächsverlauf in 2-3 Sätzen zusammen.",
            },
            {"role": "user", "content": old_text[:6000]},
        ]
        try:
            result = await self.backend.chat(prompt, think=False)
            summary = result.get("content", "")[:500]
        except Exception:
            summary = ""

        if self.memory and summary:
            try:
                self.memory("write", f"Chat: {summary[:300]}")
            except Exception:
                pass

        if summary:
            session.messages = [
                {
                    "role": "assistant",
                    "content": f"Zusammenfassung des bisherigen Gesprächs: {summary}",
                }
            ] + recent
        else:
            session.messages = recent

        self.store.replace(chat_id, session.messages)

    @staticmethod
    def _bounded_messages(messages: list[dict], budget: int) -> list[dict]:
        """Return the newest whole messages that fit into a character budget."""
        selected = []
        used = 0
        for message in reversed(messages):
            content = str(message.get("content", ""))
            size = len(content)
            if selected and used + size > budget:
                break
            if not selected and size > budget:
                trimmed = dict(message)
                trimmed["content"] = content[-budget:]
                selected.append(trimmed)
                break
            selected.append(message)
            used += size
        selected.reverse()
        return selected

    # ------------------------------------------------------------------
    # Optionaler Kontext-Injector (rückwärtskompatibel mit BACH)
    # ------------------------------------------------------------------

    def _get_extra_context(self, text: str) -> str:
        if not self.injector and not self.memory:
            return ""
        parts = []
        if self.injector:
            try:
                inj = self.injector.process(text)
                if inj:
                    parts.append("Kontext:\n" + "\n".join(str(i) for i in inj[:3]))
            except Exception:
                pass
        if self.memory:
            try:
                ctx = self.memory("context")
                if ctx and isinstance(ctx, str) and len(ctx) > 10:
                    parts.append(ctx[:2000])
            except Exception:
                pass
        return "\n\n".join(parts)
