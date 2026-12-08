"""
Sicherheitsmodell für 201miles-chat.

Provenance: extrahiert aus BACH hub/_services/chat/chat_runtime.py (read-only).
Änderungen:
  - Cross-Platform: Windows-Systempfade in BLOCKED_WRITE_PREFIXES ergänzt.
  - SAFE_BASES: Windows-Äquivalente für lesende Befehle aufgenommen.
  - Platform-Erkennung für BACH_SYSTEM_DIR entfernt (BACH-Bindung weg).
  - `SafetyPolicy` als injizierbares Objekt statt Modul-Globals.
"""

import os
import pathlib
import re
import shlex
import sys
from enum import StrEnum


class Mode(StrEnum):
    """Safe/Full tool surface.

    ``StrEnum`` rather than a ``str, Enum`` mixin so that ``str()`` and f-strings
    render ``"safe"`` instead of ``"Mode.SAFE"`` — host applications print the
    mode into chat replies and status views.
    """

    SAFE = "safe"
    FULL = "full"


def as_mode(value) -> Mode:
    """Coerce ``"safe"``/``"full"`` (or a ``Mode``) into a ``Mode``.

    Host applications carry the mode as a plain string through their control
    APIs; this makes the accepted vocabulary explicit and fail-closed (an
    unknown value raises ``ValueError`` instead of silently selecting a mode).
    Note: ``Mode`` compared and hashed like its string value even before it
    became a ``StrEnum`` (``str`` precedes ``Enum`` in the MRO), so membership
    tests with plain strings already worked; the ``StrEnum`` change only fixes
    ``str(Mode.SAFE)`` rendering ``"Mode.SAFE"`` instead of ``"safe"``.
    """
    if isinstance(value, Mode):
        return value
    return Mode(str(value).strip().lower())


# Destruktive Shell-Muster — in beiden Modi blockiert.
_BLOCKED_PATTERNS = [
    re.compile(r"rm\s+(-[rRf]+\s+)?/($|\s)", re.IGNORECASE),
    re.compile(r"rm\s+(-[rRf]+\s+)?~($|\s)", re.IGNORECASE),
    re.compile(r"mkfs\b", re.IGNORECASE),
    re.compile(r"dd\s+if=", re.IGNORECASE),
    re.compile(r">\s*/dev/sd", re.IGNORECASE),
    re.compile(r":\(\)\s*\{"),
    # Windows-Äquivalente
    re.compile(r"format\s+[a-zA-Z]:", re.IGNORECASE),
    re.compile(r"rd\s+/s\s+/q\s+[a-zA-Z]:\\", re.IGNORECASE),
    re.compile(r"remove-item\b[^\r\n]*(?:-recurse|-force)", re.IGNORECASE),
    re.compile(r"(?:clear|format)-(?:disk|volume)\b", re.IGNORECASE),
]

# Lesende Befehle, die im Safe-Mode via safe_shell erlaubt sind.
_SAFE_BASES_UNIX = frozenset(
    {
        "ls",
        "cat",
        "head",
        "tail",
        "grep",
        "wc",
        "file",
        "stat",
        "echo",
        "which",
        "whoami",
        "hostname",
        "uname",
        "df",
        "du",
        "uptime",
        "ps",
        "sw_vers",
    }
)
_SAFE_BASES_WIN = frozenset(
    {
        "where",
        "whoami",
        "hostname",
        "systeminfo",
        "tasklist",
    }
)
SAFE_BASES = _SAFE_BASES_UNIX | _SAFE_BASES_WIN

_NO_ARGUMENT_COMMANDS = frozenset({"whoami", "hostname", "uptime", "sw_vers", "systeminfo"})

# Schreibgeschützte Präfixe im Safe-Mode (Unix + Windows).
_BLOCKED_WRITE_PREFIXES_UNIX = (
    "/etc",
    "/usr",
    "/bin",
    "/sbin",
    "/System",
    "/Library",
    "/var/root",
    "/private/etc",
)
_BLOCKED_WRITE_PREFIXES_WIN = (
    r"C:\Windows",
    r"C:\Program Files",
    r"C:\Program Files (x86)",
)

CMD_TIMEOUT = 30


def _platform_blocked_prefixes() -> tuple[str, ...]:
    if sys.platform == "win32":
        return _BLOCKED_WRITE_PREFIXES_WIN
    return _BLOCKED_WRITE_PREFIXES_UNIX


class SafetyPolicy:
    """Bündelung aller Sicherheitsregeln — injizierbar statt global.

    Kann mit benutzerdefinierten ``extra_blocked_prefixes`` oder
    ``extra_patterns`` erweitert werden.
    """

    def __init__(
        self,
        extra_blocked_prefixes: tuple[str, ...] = (),
        extra_patterns: list[re.Pattern] = (),
        safe_system_dir: str = "",
    ):
        self._blocked_prefixes = _platform_blocked_prefixes() + extra_blocked_prefixes
        self._blocked_patterns = _BLOCKED_PATTERNS + list(extra_patterns)
        # Optionaler Systemordner, der im Safe-Mode nur lesend zugänglich ist.
        self._system_dir = safe_system_dir

    def is_destructive(self, cmd: str) -> bool:
        """True, wenn der Befehl einem destruktiven Muster entspricht."""
        return any(pat.search(cmd) for pat in self._blocked_patterns)

    def safe_argv(self, cmd: str) -> list[str] | None:
        """Return a trusted argv for the small read-only executable surface.

        Executables with mutating subcommands (for example ``git``, ``python``,
        package managers and ``curl``) are intentionally not accepted.  A
        command-name allowlist alone is not a read-only security boundary.
        """
        try:
            parts = shlex.split(cmd, posix=(os.name != "nt"))
        except ValueError:
            return None
        if not parts:
            return None
        executable = parts[0]
        drive, _ = os.path.splitdrive(executable)
        if drive or "/" in executable or "\\" in executable:
            # An allowlisted basename must not be used to launch an arbitrary
            # executable from a caller-controlled directory.
            return None
        base = executable.lower()
        for suffix in (".exe", ".cmd", ".bat"):
            if base.endswith(suffix):
                base = base[: -len(suffix)]
                break
        platform_bases = _SAFE_BASES_WIN if sys.platform == "win32" else _SAFE_BASES_UNIX
        if base not in platform_bases:
            return None
        if base in _NO_ARGUMENT_COMMANDS and len(parts) != 1:
            return None

        if sys.platform == "win32":
            trusted_roots = [pathlib.Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"]
            # Git for Windows can shadow commands such as ``whoami`` with an
            # executable below ``Program Files\Git\usr\bin``. Prefer the
            # allowlisted Windows binary from System32 instead of rejecting a
            # safe command merely because an untrusted PATH entry came first.
            names = [executable]
            if pathlib.Path(executable).suffix == "":
                names.append(executable + ".exe")
            resolved = next(
                (
                    candidate.resolve()
                    for root in trusted_roots
                    for name in names
                    if (candidate := root / name).is_file()
                ),
                None,
            )
            if resolved is None:
                return None
            if not any(
                resolved == root.resolve() or root.resolve() in resolved.parents
                for root in trusted_roots
            ):
                return None
            return [str(resolved), *parts[1:]]
        else:
            trusted_roots = (
                pathlib.Path("/bin"),
                pathlib.Path("/usr/bin"),
                pathlib.Path("/sbin"),
                pathlib.Path("/usr/sbin"),
            )
            allowed_target_roots = (
                *trusted_roots,
                pathlib.Path("/usr/lib"),
                pathlib.Path("/usr/libexec"),
            )
            candidate = next(
                (
                    root / executable
                    for root in trusted_roots
                    if (root / executable).is_file() and os.access(root / executable, os.X_OK)
                ),
                None,
            )
            if candidate is None:
                return None
            resolved = candidate.resolve()
            if not any(
                resolved == root.resolve() or root.resolve() in resolved.parents
                for root in allowed_target_roots
            ):
                return None
            # Preserve the allowlisted symlink path as argv[0] so multicall
            # binaries (e.g. Ubuntu 26.04 rust-coreutils) retain command identity.
            return [str(candidate), *parts[1:]]

    def is_safe_command(self, cmd: str) -> bool:
        """True if ``cmd`` can be resolved to a trusted read-only executable."""
        return self.safe_argv(cmd) is not None

    def check_write_path(self, path_str: str, mode: Mode) -> str | None:
        """Gibt Fehlermeldung zurück, wenn der Pfad im Safe-Mode gesperrt ist.

        Returns ``None`` wenn der Zugriff erlaubt ist.
        """
        if mode != Mode.SAFE:
            return None
        import pathlib

        p = pathlib.Path(path_str).resolve()
        for prefix in self._blocked_prefixes:
            blocked = pathlib.Path(prefix).resolve()
            if p == blocked or blocked in p.parents:
                return f"Schreibzugriff auf {prefix} im Safe-Mode nicht erlaubt"
        if self._system_dir:
            system_dir = pathlib.Path(self._system_dir).resolve()
            if p == system_dir or system_dir in p.parents:
                return "Schreibzugriff auf Systemverzeichnis im Safe-Mode nicht erlaubt"
        return None


# Standard-Policy (ohne system_dir-Einschränkung).
default_policy = SafetyPolicy()
