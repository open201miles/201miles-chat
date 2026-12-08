# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""Injectable tool providers and string/enum mode handling."""

import pytest

from miles201_chat import (
    ChatRuntime,
    Mode,
    SafetyPolicy,
    ToolProvider,
    ToolRegistry,
    MCPToolProvider,
    as_mode,
    tool_def,
)


class _Backend:
    manages_own_tools = False

    def __init__(self, script=None):
        self.script = list(script or [{"content": "fertig"}])
        self.seen_tools = []

    def get_default_model(self):
        return "test-model"

    async def chat(self, messages, tools=None, think=True, model=None):
        self.seen_tools.append([t["function"]["name"] for t in (tools or [])])
        return self.script.pop(0) if self.script else {"content": "fertig"}

    def tool_response_message(self, content, tool_call_id=""):
        return {"role": "tool", "content": content}


# ---------------------------------------------------------------------------
# as_mode / ChatSession.mode
# ---------------------------------------------------------------------------


class TestModeCoercion:
    def test_plain_strings_become_mode_members(self):
        assert as_mode("full") is Mode.FULL
        assert as_mode(" SAFE ") is Mode.SAFE
        assert as_mode(Mode.FULL) is Mode.FULL

    def test_mode_renders_as_its_value(self):
        """Hosts print the mode into chat replies; ``Mode.SAFE`` would leak the repr."""
        assert str(Mode.SAFE) == "safe"
        assert f"Modus: {Mode.FULL}" == "Modus: full"

    def test_unknown_mode_is_rejected(self):
        with pytest.raises(ValueError):
            as_mode("root")

    def test_session_assignment_from_a_string_is_coerced(self):
        runtime = ChatRuntime(_Backend())
        session = runtime.get_session("c1")
        session.mode = "full"
        assert session.mode is Mode.FULL
        # `.value` is used when building the system prompt — a raw str would break it.
        assert "Modus=full" in runtime.build_system_prompt(session)

    def test_string_mode_selects_the_full_tool_surface(self):
        """Contract: a plain ``"full"`` string selects the Full tool surface.
        (This already held before 0.2.0 -- ``Mode`` hashed like its string value;
        the test pins the behaviour rather than fixing a regression.)"""
        registry = ToolRegistry()
        session_tools = {t["function"]["name"] for t in registry.get_tools("full")}
        assert "execute_command" in session_tools
        assert "execute_command" not in {
            t["function"]["name"] for t in registry.get_tools("safe")
        }

    def test_registry_execute_accepts_a_string_mode(self):
        registry = ToolRegistry()
        assert "nicht im" not in registry.execute("get_datetime", {}, "safe")


# ---------------------------------------------------------------------------
# ToolProvider protocol
# ---------------------------------------------------------------------------


class _CountingProvider:
    """A host-owned provider that is deliberately not a ToolRegistry."""

    def __init__(self):
        self.calls = []

    def get_tools(self, mode):
        return [tool_def("host_tool", "Host-Werkzeug", {})]

    def execute(self, name, args, mode):
        self.calls.append((name, args, mode))
        return f"host:{name}"


class TestToolProvider:
    def test_registry_satisfies_the_protocol(self):
        assert isinstance(ToolRegistry(), ToolProvider)
        assert isinstance(_CountingProvider(), ToolProvider)

    @pytest.mark.asyncio
    async def test_custom_provider_drives_the_tool_loop(self):
        provider = _CountingProvider()
        backend = _Backend([
            {"tool_calls": [{"function": {"name": "host_tool", "arguments": {}}}]},
            {"content": "erledigt"},
        ])
        runtime = ChatRuntime(backend, registry=provider)

        assert await runtime.process("los", "c1") == "erledigt"
        assert provider.calls == [("host_tool", {}, Mode.SAFE)]
        assert backend.seen_tools[0] == ["host_tool"]

    def test_provider_without_a_policy_attribute_is_accepted(self):
        """A bare provider has no ``.policy``; injecting one with a policy must not crash."""
        runtime = ChatRuntime(
            _Backend(), registry=_CountingProvider(), policy=SafetyPolicy()
        )
        assert runtime.registry.get_tools(Mode.SAFE)[0]["function"]["name"] == "host_tool"


class TestMCPToolProvider:
    def test_mcp_provider_satisfies_protocol(self):
        provider = MCPToolProvider()
        assert isinstance(provider, ToolProvider)

    def test_mcp_provider_add_tool_and_execute_custom(self):
        provider = MCPToolProvider()
        provider.add_tool(
            name="calculate_sum",
            description="Add two numbers",
            parameters={
                "type": "object",
                "properties": {
                    "a": {"type": "number"},
                    "b": {"type": "number"},
                },
                "required": ["a", "b"],
            },
            handler=lambda name, args: str(args.get("a", 0) + args.get("b", 0)),
        )

        tools = provider.get_tools(Mode.SAFE)
        assert len(tools) == 1
        assert tools[0]["function"]["name"] == "calculate_sum"
        assert tools[0]["function"]["parameters"]["required"] == ["a", "b"]

        res = provider.execute("calculate_sum", {"a": 10, "b": 32})
        assert res == "42"

    def test_mcp_provider_not_running_error(self):
        provider = MCPToolProvider()
        provider.add_tool("remote_call", "Remote tool")
        res = provider.execute("remote_call", {})
        assert "MCP-Server nicht aktiv" in res

    def test_mcp_provider_register_into_tool_registry(self):
        registry = ToolRegistry()
        mcp = MCPToolProvider()
        mcp.add_tool("mcp_echo", "Echo text", handler=lambda n, a: f"echo:{a.get('text')}")

        registered = mcp.register_into(registry, modes={Mode.SAFE, Mode.FULL})
        assert registered == ["mcp_echo"]

        tools = registry.get_tools(Mode.SAFE)
        tool_names = [t["function"]["name"] for t in tools]
        assert "mcp_echo" in tool_names

        exec_res = registry.execute("mcp_echo", {"text": "hello"}, Mode.SAFE)
        assert exec_res == "echo:hello"
