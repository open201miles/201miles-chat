"""
201miles-chat — backend-agnostische Chat-Runtime.

Provenance: extrahiert und bereinigt aus
  BACH hub/_services/chat/chat_runtime.py
  BACH hub/_services/llm/model_backend.py
  (read-only; kein bach_api/bach.db-Import)
"""

from miles201_chat.backend import (
    ModelBackend,
    OllamaBackend,
    OpenAIBackend,
    LMStudioBackend,
    HermesBackend,
    AnthropicBackend,
    CLIBackend,
    create_backend,
)
from miles201_chat.inference_queue_policy import (
    MAX_CONSECUTIVE_FOREGROUND,
    QueuePolicyError,
    QueueSelection,
    QueueTicket,
    select_next_ticket,
)
from miles201_chat.runtime import ChatRuntime, ChatSession, RunResult, RunStatus
from miles201_chat.security import SafetyPolicy, Mode, as_mode
from miles201_chat.store import ChatStore, SQLiteChatStore
from miles201_chat.tools import MCPToolProvider, ToolProvider, ToolRegistry, tool_def

__version__ = "0.3.3"

__all__ = [
    "ModelBackend",
    "OllamaBackend",
    "OpenAIBackend",
    "LMStudioBackend",
    "HermesBackend",
    "AnthropicBackend",
    "CLIBackend",
    "create_backend",
    "QueuePolicyError",
    "QueueTicket",
    "QueueSelection",
    "MAX_CONSECUTIVE_FOREGROUND",
    "select_next_ticket",
    "ChatRuntime",
    "ChatSession",
    "RunResult",
    "RunStatus",
    "SafetyPolicy",
    "Mode",
    "as_mode",
    "ChatStore",
    "SQLiteChatStore",
    "ToolProvider",
    "ToolRegistry",
    "MCPToolProvider",
    "tool_def",
    "__version__",
]
