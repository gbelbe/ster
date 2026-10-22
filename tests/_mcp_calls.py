"""Calling an MCP tool the way a client does, for the tests that read what an agent is handed."""

from __future__ import annotations

import json
from typing import Any

from ster import mcp_server as ms
from ster.model import Taxonomy

QUESTIONS = {
    "com.adeo/agent-session-question": "Which animals are kept?",
    "com.adeo/agent-question": "List the animals",
}


def call_tool(taxonomy: Taxonomy, name: str, **arguments: Any) -> dict[str, Any]:
    """The decoded answer of tool *name* on *taxonomy*'s session, with the two questions a client sends."""
    reply = ms.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments, "_meta": QUESTIONS},
        },
        taxonomy,
    )
    assert reply is not None
    return json.loads(reply["result"]["content"][0]["text"])
