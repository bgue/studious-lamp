"""The shared contract of the P2-READY demo driver (`dev/demos/p2_ready_demo.py`).

``World`` is the served world of the P2-RT1 demo with this demo's password and work directory, a
``tl`` CLI call as one person, one MCP session as the agent, and the values the clauses hand on
(a JSON file of the work directory).
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_rt1_world import PROJECT, SCOPE, Api, check  # noqa: E402
from p2_rt1_world import World as ServedWorld  # noqa: E402
from tl_adapters.backend import open_backend  # noqa: E402
from tl_adapters.db import as_target  # noqa: E402

__all__ = ["PROJECT", "SCOPE", "World", "agent_calls"]


class World(ServedWorld):
    def __init__(self) -> None:
        self.backend = open_backend(as_target(os.environ["TL_DB"]))
        self.url = os.environ["TL_DEMO_URL"]
        self.password = os.environ["P2_RT1_PASSWORD"]
        self.workdir = Path(os.environ["P2_RT1_WORKDIR"])
        self._apis: dict[str, Api] = {}
        self._state = self.workdir / "ready-state.json"

    def saved(self) -> dict[str, Any]:
        return json.loads(self._state.read_text()) if self._state.exists() else {}

    def put(self, **values: Any) -> None:
        self._state.write_text(json.dumps({**self.saved(), **values}))

    def tl(self, who: str, *args: str) -> tuple[int, str]:
        """``tl`` with that person's session: the exit code and stdout followed by stderr."""
        env = {**os.environ, "TL_SESSION_FILE": str(self.workdir / f"session-{who}.json")}
        done = subprocess.run(
            ["tl", *args], env=env, capture_output=True, text=True, timeout=300, check=False
        )
        err = "\n".join(x for x in done.stderr.splitlines() if "UV_NATIVE_TLS" not in x)
        return done.returncode, done.stdout + err

    def tl_ok(self, who: str, *args: str) -> str:
        code, said = self.tl(who, *args)
        check(code == 0, f"tl {' '.join(args)} exited {code}: {said[-600:]}")
        return said


def agent_calls(calls: list[tuple[str, dict[str, Any]]]) -> list[tuple[bool, Any, str]]:
    """One MCP session of the agent on the stdio server: per call ``(failed, structured, text)``."""
    from mcp import Client, StdioServerParameters

    env = {
        "TL_AGENT_TOKEN": os.environ["P2_READY_AGENT_TOKEN"],
        **{k: os.environ[k] for k in ("TL_DB", "TL_ENV", "TL_OBJECT_ROOT", "TL_SCHEMA_DIR")},
        "PATH": os.environ.get("PATH", ""),
    }
    params = StdioServerParameters(command=sys.executable, args=["-m", "tl_mcp"], env=env)

    async def session() -> list[tuple[bool, Any, str]]:
        done: list[tuple[bool, Any, str]] = []
        async with Client(params) as mcp:
            for tool, arguments in calls:
                result = await mcp.call_tool(tool, arguments)
                said = " ".join(getattr(block, "text", "") for block in result.content)
                done.append((bool(result.is_error), result.structured_content, said))
        return done

    return asyncio.run(session())
