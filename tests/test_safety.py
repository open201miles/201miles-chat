"""
Tests für das Safe-Mode-Sicherheitsmodell.

Szenarien:
  1. Destruktive Befehle werden blockiert (beide Modi).
  2. Safe-Shell erlaubt nur Whitelist-Befehle.
  3. Schreibzugriff auf Systempfade im Safe-Mode gesperrt.
  4. Im Full-Mode sind Systempfad-Schreibzugriffe erlaubt (kein policy-Fehler).
"""

import io
import sys
import pytest

from miles201_chat.security import SafetyPolicy, Mode
from miles201_chat.tools import ToolRegistry
from miles201_chat import tools


policy = SafetyPolicy()


# ---------------------------------------------------------------------------
# Test 1: Destruktive Muster werden erkannt
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cmd",
    [
        "rm -rf /",
        "rm -rf ~",
        "mkfs /dev/sda",
        "dd if=/dev/zero of=/dev/sda",
        ":(){:|:&};:",  # Fork-Bomb
    ],
)
def test_destructive_commands_blocked(cmd):
    assert policy.is_destructive(cmd), f"Sollte blockiert werden: {cmd!r}"


# ---------------------------------------------------------------------------
# Test 2: Safe-Shell-Whitelist
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cmd,expected",
    [
        ("ls -la /tmp", sys.platform != "win32"),
        ("cat /etc/hosts", sys.platform != "win32"),
        ("git log --oneline", False),
        ("git clean -fdx", False),
        ("curl https://example.com", False),
        ("python --version", False),
        ("rm file.txt", False),
        ("dd if=/dev/urandom of=/tmp/x", False),
    ],
)
def test_safe_shell_whitelist(cmd, expected):
    assert policy.is_safe_command(cmd) == expected, f"safe_command({cmd!r}) soll {expected}"


# ---------------------------------------------------------------------------
# Test 3: Schreibzugriff auf Systempfade im Safe-Mode gesperrt
# ---------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="Unix-Pfade nur auf Unix")
@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "/usr/local/bin/evil",
        "/bin/rm",
    ],
)
def test_write_blocked_unix_safe_mode(path):
    err = policy.check_write_path(path, Mode.SAFE)
    assert err is not None, f"Schreibzugriff auf {path!r} sollte gesperrt sein"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-Pfade nur auf Windows")
@pytest.mark.parametrize(
    "path",
    [
        r"C:\Windows\System32\evil.dll",
        r"C:\Program Files\SomeApp\hack.exe",
    ],
)
def test_write_blocked_windows_safe_mode(path):
    err = policy.check_write_path(path, Mode.SAFE)
    assert err is not None, f"Schreibzugriff auf {path!r} sollte gesperrt sein"


# ---------------------------------------------------------------------------
# Test 4: Im Full-Mode kein policy-Fehler für Systempfade
# ---------------------------------------------------------------------------


@pytest.mark.skipif(sys.platform == "win32", reason="Unix-Pfade nur auf Unix")
def test_write_allowed_full_mode_unix():
    err = policy.check_write_path("/etc/test_file", Mode.FULL)
    assert err is None, "Im Full-Mode sollte kein Policy-Fehler entstehen"


# ---------------------------------------------------------------------------
# Test 5: Safe-Mode exponiert keine Schreib- oder Full-Mode-Tools
# ---------------------------------------------------------------------------


def test_safe_mode_does_not_expose_write_tools():
    registry = ToolRegistry()

    safe_names = {tool["function"]["name"] for tool in registry.get_tools(Mode.SAFE)}
    full_names = {tool["function"]["name"] for tool in registry.get_tools(Mode.FULL)}
    write_tools = {"read_file_write", "edit_file", "create_directory", "execute_command"}

    assert safe_names.isdisjoint(write_tools)
    assert write_tools.issubset(full_names)


def test_execute_rejects_tool_unavailable_in_mode(tmp_path):
    registry = ToolRegistry()
    target = tmp_path / "safe-mode-write.txt"

    result = registry.execute(
        "read_file_write",
        {"path": str(target), "content": "should not be written"},
        Mode.SAFE,
    )

    assert "nicht im safe-Modus verfügbar" in result
    assert not target.exists()

    full_result = registry.execute(
        "read_file_write",
        {"path": str(target), "content": "written in full mode"},
        Mode.FULL,
    )

    assert "Geschrieben:" in full_result
    assert target.read_text(encoding="utf-8") == "written in full mode"


def test_safe_shell_rejects_shell_metacharacters():
    registry = ToolRegistry()

    result = registry.execute(
        "safe_shell",
        {"command": "echo ok; echo injected"},
        Mode.SAFE,
    )

    assert "Shell-Metazeichen" in result


def test_safe_shell_executes_without_shell(monkeypatch):
    calls = []

    class FakeProcess:
        stdout = io.BytesIO(b"ok\n")
        stderr = io.BytesIO(b"")

        def wait(self, timeout):
            return 0

        def kill(self):
            raise AssertionError("successful process must not be killed")

    def fake_popen(argv, **kwargs):
        calls.append((argv, kwargs))
        return FakeProcess()

    monkeypatch.setattr(tools.subprocess, "Popen", fake_popen)

    registry = ToolRegistry()
    result = registry.execute("safe_shell", {"command": "whoami"}, Mode.SAFE)

    assert result == "ok\n"
    assert calls[0][0][-1].lower().endswith(("whoami", "whoami.exe"))
    assert len(calls[0][0]) == 1
    assert calls[0][1]["shell"] is False
