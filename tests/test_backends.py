"""Backend protocol and CLI process regression tests."""

from __future__ import annotations

import asyncio
import io
import subprocess
import sys

import httpx
import pytest
import miles201_chat.backend as backend_module

from miles201_chat.backend import (
    AnthropicBackend,
    CLIBackend,
    LMStudioBackend,
    HermesBackend,
    OllamaBackend,
    OpenAIBackend,
    create_backend,
)
from miles201_chat.runtime import ChatRuntime
from miles201_chat.tools import ToolRegistry, tool_def


class FakeResponse:
    def __init__(self, payload, error=None):
        self.payload = payload
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return self.payload


class FakeAsyncClient:
    responses = []
    payloads = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def post(self, *_args, **kwargs):
        self.payloads.append(kwargs["json"])
        return self.responses.pop(0)


@pytest.mark.asyncio
async def test_anthropic_tool_round_trip_preserves_protocol(monkeypatch):
    FakeAsyncClient.responses = [
        FakeResponse(
            {"content": [{"type": "tool_use", "id": "tool-1", "name": "echo", "input": {"x": "y"}}]}
        ),
        FakeResponse({"content": [{"type": "text", "text": "done"}]}),
    ]
    FakeAsyncClient.payloads = []
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    registry = ToolRegistry()
    registry.register(
        tool_def("echo", "echo", {"x": {"type": "string"}}),
        lambda *_args: "tool-result",
    )

    answer = await ChatRuntime(AnthropicBackend("key"), registry=registry).process(
        "go", "anthropic"
    )

    assert answer == "done"
    second_messages = FakeAsyncClient.payloads[1]["messages"]
    assert second_messages[-2] == {
        "role": "assistant",
        "content": [{"type": "tool_use", "id": "tool-1", "name": "echo", "input": {"x": "y"}}],
    }
    assert second_messages[-1]["content"][0]["tool_use_id"] == "tool-1"


@pytest.mark.asyncio
async def test_anthropic_combines_all_system_messages(monkeypatch):
    FakeAsyncClient.responses = [FakeResponse({"content": [{"type": "text", "text": "ok"}]})]
    FakeAsyncClient.payloads = []
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    await AnthropicBackend("key").chat(
        [
            {"role": "system", "content": "base policy"},
            {"role": "system", "content": "summary context"},
            {"role": "user", "content": "hello"},
        ]
    )

    assert FakeAsyncClient.payloads[0]["system"] == "base policy\n\nsummary context"


@pytest.mark.asyncio
async def test_openai_tool_id_is_returned_with_normalized_call(monkeypatch):
    FakeAsyncClient.responses = [
        FakeResponse(
            {
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call-123",
                                    "function": {"name": "echo", "arguments": '{"x": 1}'},
                                }
                            ],
                        }
                    }
                ]
            }
        )
    ]
    FakeAsyncClient.payloads = []
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await OpenAIBackend(api_key="key").chat([{"role": "user", "content": "go"}])

    assert result["tool_calls"] == [
        {"id": "call-123", "function": {"name": "echo", "arguments": {"x": 1}}}
    ]


@pytest.mark.asyncio
async def test_ollama_keep_alive_static_value_remains_supported(monkeypatch):
    FakeAsyncClient.responses = [FakeResponse({"message": {"content": "ok"}})]
    FakeAsyncClient.payloads = []
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    result = await OllamaBackend(keep_alive="10m").chat(
        [{"role": "user", "content": "go"}]
    )

    assert result["content"] == "ok"
    assert FakeAsyncClient.payloads[0]["keep_alive"] == "10m"


def test_factory_injects_keep_alive_resolver_into_ollama_only():
    def resolver():
        return 0

    backend = create_backend(
        {"type": "ollama", "keep_alive": "10m"},
        keep_alive_resolver=resolver,
    )

    assert isinstance(backend, OllamaBackend)
    assert backend.keep_alive == "10m"
    assert backend.keep_alive_resolver is resolver


@pytest.mark.asyncio
async def test_ollama_keep_alive_resolver_is_safe_for_parallel_requests(monkeypatch):
    payloads = []
    callback_calls = []
    inflight = 0
    max_inflight = 0

    class ParallelFakeAsyncClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

        async def post(self, *_args, **kwargs):
            nonlocal inflight, max_inflight
            payloads.append(kwargs["json"])
            inflight += 1
            max_inflight = max(max_inflight, inflight)
            await asyncio.sleep(0)
            inflight -= 1
            return FakeResponse({"message": {"content": "ok"}})

    def resolver():
        callback_calls.append(True)
        return "5m"

    monkeypatch.setattr(httpx, "AsyncClient", ParallelFakeAsyncClient)
    backend = OllamaBackend(keep_alive_resolver=resolver)

    await asyncio.gather(
        backend.chat([{"role": "user", "content": "one"}]),
        backend.chat([{"role": "user", "content": "two"}]),
    )

    assert len(callback_calls) == 2
    assert len(payloads) == 2
    assert all(payload["keep_alive"] == "5m" for payload in payloads)
    assert max_inflight == 2


@pytest.mark.asyncio
async def test_ollama_keep_alive_resolver_failure_fails_closed(monkeypatch, caplog):
    FakeAsyncClient.responses = [FakeResponse({"message": {"content": "ok"}})]
    FakeAsyncClient.payloads = []
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    def resolver():
        raise RuntimeError("lock state unavailable")

    backend = OllamaBackend(keep_alive="10m", keep_alive_resolver=resolver)
    with caplog.at_level("ERROR", logger=backend_module.__name__):
        await backend.chat([{"role": "user", "content": "go"}])

    assert "keep_alive" not in FakeAsyncClient.payloads[0]
    assert "resolver failed" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "backend",
    [OllamaBackend(), OpenAIBackend(api_key="key"), AnthropicBackend("key")],
)
async def test_http_backends_reject_error_status(monkeypatch, backend):
    request = httpx.Request("POST", "https://example.test")
    response = httpx.Response(500, request=request)
    error = httpx.HTTPStatusError("server error", request=request, response=response)
    FakeAsyncClient.responses = [FakeResponse({}, error=error)]
    FakeAsyncClient.payloads = []
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    with pytest.raises(httpx.HTTPStatusError):
        await backend.chat([{"role": "user", "content": "go"}])


def test_codex_cli_uses_current_read_only_exec_contract():
    backend = CLIBackend(cli_name="codex", cli_path="codex", default_model="model-x")
    command = backend._build_command("model-x")

    assert "exec" in command
    assert command[command.index("-s") + 1] == "read-only"
    assert "--skip-git-repo-check" in command
    assert "--ephemeral" in command
    assert "--quiet" not in command
    assert "--approval-mode" not in command
    assert "--continue" not in command


def test_factory_forwards_cli_timeout_and_mode():
    backend = create_backend(
        {
            "type": "codex-cli",
            "timeout": 17,
            "permission_mode": "full",
        }
    )

    assert isinstance(backend, CLIBackend)
    assert backend.timeout == 17
    assert backend.permission_mode == "full"
    assert "danger-full-access" in backend._build_command(backend.default_model)


def test_restricted_cli_rejects_non_read_only_tools():
    with pytest.raises(ValueError, match="nicht-lesende Tools"):
        CLIBackend(
            cli_path="claude",
            permission_mode="restricted",
            allowed_tools="Read,Bash",
        )


@pytest.mark.asyncio
async def test_safe_runtime_refuses_full_cli_backend(monkeypatch, tmp_path):
    backend = CLIBackend(
        cli_path="claude",
        cwd=str(tmp_path),
        permission_mode="full",
    )
    monkeypatch.setattr(
        backend,
        "_run_subprocess",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            AssertionError("full CLI should not start in safe mode")
        ),
    )
    runtime = ChatRuntime(backend)
    session = runtime.get_session("safe-cli")
    session.messages = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": "x" * 4_000}
        for index in range(8)
    ]

    answer = await runtime.process("hello", "safe-cli")

    assert "Full-CLI-Zugriff" in answer


def test_cli_timeout_kills_process_without_pipe_reader_deadlock(monkeypatch, tmp_path):
    class FakeProcess:
        returncode = None

        def __init__(self):
            self.killed = False
            self.stdin = io.BytesIO()
            self.stdout = io.BytesIO()
            self.stderr = io.BytesIO()

        def kill(self):
            self.killed = True

        def wait(self, timeout):
            if not self.killed:
                raise subprocess.TimeoutExpired("fake", timeout)
            self.returncode = -9
            return self.returncode

    process = FakeProcess()
    monkeypatch.setattr(subprocess, "Popen", lambda *_args, **_kwargs: process)
    backend = CLIBackend(cli_path="fake", cwd=str(tmp_path), timeout=1)

    result = backend._run_subprocess(["fake"], "prompt", {}, 0)

    assert process.killed is True
    assert result == "Fehler: Timeout nach 1s"


def test_cli_subprocess_is_started_in_an_isolated_process_group(monkeypatch, tmp_path):
    captured = {}

    class FakeProcess:
        returncode = 0
        stdin = io.BytesIO()
        stdout = io.BytesIO()
        stderr = io.BytesIO()

        def wait(self, timeout):
            return 0

    def fake_popen(*_args, **kwargs):
        captured.update(kwargs)
        return FakeProcess()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    backend = CLIBackend(cli_path="fake", cwd=str(tmp_path), timeout=1)

    backend._run_subprocess(["fake"], "prompt", {}, 0x00000200)

    assert captured["start_new_session"] is (sys.platform != "win32")
    if sys.platform == "win32":
        assert captured["creationflags"] & 0x00000200


def test_windows_tree_kill_failure_falls_back_to_parent_kill(monkeypatch):
    class FakeProcess:
        pid = 123

        def __init__(self):
            self.killed = False

        def kill(self):
            self.killed = True

        def wait(self, timeout):
            if not self.killed:
                raise subprocess.TimeoutExpired("fake", timeout)
            return -9

    process = FakeProcess()
    monkeypatch.setattr(backend_module.sys, "platform", "win32")
    monkeypatch.setattr(backend_module.Path, "is_file", lambda _self: True)
    monkeypatch.setattr(
        backend_module.subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess([], 1),
    )

    CLIBackend._terminate_process_tree(process)

    assert process.killed is True


def test_lmstudio_factory_and_defaults():
    backend = create_backend({"type": "lmstudio"})
    assert isinstance(backend, LMStudioBackend)
    assert backend.base_url == "http://localhost:1234/v1"
    assert backend.api_key == "lm-studio"
    assert backend.default_model == "auto"

    # Alias check
    backend2 = create_backend({"type": "lm-studio", "base_url": "http://127.0.0.1:1234/v1"})
    assert isinstance(backend2, LMStudioBackend)
    assert backend2.base_url == "http://127.0.0.1:1234/v1"


@pytest.mark.asyncio
async def test_lmstudio_model_autodetection_and_chat(monkeypatch):
    class FakeSyncResponse:
        def __init__(self, payload):
            self._payload = payload
        def raise_for_status(self):
            pass
        def json(self):
            return self._payload

    def fake_get(url, headers=None, timeout=None):
        if url.endswith("/models"):
            return FakeSyncResponse({
                "data": [
                    {"id": "qwen2.5-coder-7b", "state": "loaded"},
                    {"id": "deepseek-coder-6.7b"},
                ]
            })
        raise ValueError(f"Unexpected GET URL: {url}")

    FakeAsyncClient.responses = [
        FakeResponse({
            "choices": [{"message": {"role": "assistant", "content": "Antwort aus LM Studio"}}]
        })
    ]
    FakeAsyncClient.payloads = []

    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    backend = LMStudioBackend()
    models = backend.list_models()
    assert models == ["qwen2.5-coder-7b", "deepseek-coder-6.7b"]
    assert backend.get_default_model() == "qwen2.5-coder-7b"

    result = await backend.chat([{"role": "user", "content": "Hallo LM"}])
    assert result["content"] == "Antwort aus LM Studio"
    assert FakeAsyncClient.payloads[0]["model"] == "qwen2.5-coder-7b"


def test_lmstudio_availability(monkeypatch):
    backend = LMStudioBackend()

    # Case 1: Ready with models
    class FakeSyncResponse:
        def __init__(self, payload, code=200):
            self._payload = payload
            self.status_code = code
        def raise_for_status(self):
            if self.status_code != 200:
                req = httpx.Request("GET", "http://fake")
                resp = httpx.Response(self.status_code, request=req)
                raise httpx.HTTPStatusError("Error", request=req, response=resp)
        def json(self):
            return self._payload

    monkeypatch.setattr(
        httpx,
        "get",
        lambda _url, headers=None, timeout=None: FakeSyncResponse({
            "data": [{"id": "mistral-7b"}]
        }),
    )
    ok, msg = backend.availability()
    assert ok is True
    assert msg == "bereit"

    # Case 2: Specific model missing
    ok, msg = backend.availability(model="llama-3")
    assert ok is False
    assert "Modell fehlt: llama-3" in msg

    # Case 3: Empty models
    monkeypatch.setattr(
        httpx,
        "get",
        lambda _url, headers=None, timeout=None: FakeSyncResponse({"data": []}),
    )
    ok, msg = backend.availability()
    assert ok is False
    assert "kein Modell in LM Studio geladen" in msg

    # Case 4: Offline / network error
    def fake_error(_url, headers=None, timeout=None):
        raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "get", fake_error)
    ok, msg = backend.availability()
    assert ok is False
    assert msg == "nicht erreichbar"


@pytest.mark.asyncio
async def test_hermes_backend_factory_and_openrouter_headers(monkeypatch):
    backend = create_backend({"type": "hermes", "api_key": "test-openrouter-key-mock"})
    assert isinstance(backend, HermesBackend)
    assert backend.default_model == "nousresearch/hermes-3-llama-3.1-8b"

    headers = backend._get_headers()
    assert headers["Authorization"] == "Bearer test-openrouter-key-mock"
    assert headers["HTTP-Referer"] == "https://github.com/open201miles/201miles-chat"
    assert headers["X-Title"] == "201miles Chat"


@pytest.mark.asyncio
async def test_hermes_backend_xml_tool_call_fallback(monkeypatch):
    backend = HermesBackend(api_key="test")

    raw_xml_reply = (
        "Ich werde den Ordner auflisten:\n"
        "<tool_call>\n"
        '{"name": "list_directory", "arguments": {"path": "/tmp"}}\n'
        "</tool_call>\n"
        "Gleich habe ich das Ergebnis."
    )

    FakeAsyncClient.responses = [
        FakeResponse({
            "choices": [{"message": {"role": "assistant", "content": raw_xml_reply}}]
        })
    ]
    FakeAsyncClient.payloads = []
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    res = await backend.chat([{"role": "user", "content": "list dir"}])
    assert res["tool_calls"] is not None
    assert len(res["tool_calls"]) == 1
    assert res["tool_calls"][0]["function"]["name"] == "list_directory"
    assert res["tool_calls"][0]["function"]["arguments"] == {"path": "/tmp"}
    # Verify <tool_call> tag is stripped from visible content
    assert "<tool_call>" not in res["content"]
    assert "Ich werde den Ordner auflisten:" in res["content"]


@pytest.mark.asyncio
async def test_hermes_backend_thought_handling(monkeypatch):
    backend = HermesBackend(api_key="test")

    thought_reply = (
        "<thought>\n"
        "Der Benutzer fragt nach dem Wetter. Ich sollte nachsehen.\n"
        "</thought>\n"
        "Hier ist die Antwort zum Wetter."
    )

    FakeAsyncClient.responses = [
        FakeResponse({
            "choices": [{"message": {"role": "assistant", "content": thought_reply}}]
        })
    ]
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)

    # When think=False, thought tag is stripped
    res = await backend.chat([{"role": "user", "content": "wetter"}], think=False)
    assert "<thought>" not in res["content"]
    assert res["content"] == "Hier ist die Antwort zum Wetter."
    assert "Der Benutzer fragt nach dem Wetter." in res["raw_message"]["thought"]
