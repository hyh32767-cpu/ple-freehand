"""Freehand with PLE shell and MCP transports, plus per-call accounting."""

import json
import os
import re
import shlex
import time
import urllib.request
from pathlib import Path

from freehand import mcp
from freehand.cli import main
from freehand.runtime.agent import DEFAULT_CONFIG, Agent, truncate_middle
from freehand.runtime.providers import Chat


def call_mcp(command, servers, timeout):
    """Only structured calls to servers advertised by this task. No local shell."""
    try:
        argv = shlex.split(command)
        if len(argv) not in (4, 5, 6) or argv[3] not in servers:
            raise ValueError("unknown server or missing arguments")
        action, name = argv[2:4]
        with mcp.Client(name, {"url": servers[name]}, timeout=timeout) as client:
            if action == "tools" and len(argv) <= 5:
                tools = client.tools()
                if len(argv) == 5:
                    tools = [t for t in tools if t["name"] == argv[4]]
                return {"output": json.dumps(tools, ensure_ascii=False)}
            if action == "call" and len(argv) >= 5:
                payload = json.loads(argv[5]) if len(argv) == 6 else {}
                if not isinstance(payload, dict):
                    raise ValueError("expected a JSON object")
                data = client.call(argv[4], payload)
                return {
                    "ok": not data.get("isError"),
                    "output": json.dumps(data, ensure_ascii=False),
                }
            raise ValueError("invalid MCP command")
    except (ValueError, OSError, mcp.McpError) as exc:
        return {
            "ok": False,
            "error": f"MCP request failed: {exc}".replace(
                os.environ["TASK_RELAY_URL"], "[task relay]"
            ),
        }


def dispatch(cmd, timeout):
    servers = json.loads(os.environ.get("PLE_MCP", "{}"))
    if servers and re.match(r"^\s*freehand\s+mcp\s+", cmd):
        return call_mcp(cmd, servers, timeout)
    url = os.environ["TASK_RELAY_URL"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[1-9][0-9]*/[A-Za-z0-9_-]+", url):
        raise RuntimeError("No authenticated task relay")
    req = urllib.request.Request(
        url + "/exec",
        data=json.dumps({"command": cmd, "timeout_sec": timeout}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            req, timeout=min(timeout, 3600) + 30
        ) as res:
            return json.load(res)
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": f"[task relay error: {type(exc).__name__}]"}


def remote_bash(agent, args, index):
    agent._check_cancel()
    cmd = str(args.get("command") or "")
    raw = args.get("timeout_s")
    try:
        timeout = int(
            float(raw if raw is not None else agent.cfg.get("bash_timeout_s") or 120)
        )
    except (TypeError, ValueError, OverflowError):
        return "bash: timeout_s must be a number of seconds"
    if not cmd or not 1 <= timeout <= 86400:
        return "bash: invalid command or timeout"
    start = time.monotonic()
    result = dispatch(cmd, timeout)
    agent._check_cancel()
    text = str(result.get("output") or result.get("error") or "")
    path = agent.out_path(index)
    path.write_text(text, encoding="utf-8")
    elapsed = time.monotonic() - start
    rc = result.get("exit_code", 0 if result.get("ok", True) else 1)
    killed = bool(result.get("timed_out"))
    agent.meta["bash_calls"] += 1
    limit = agent.cfg["tool_output_max_chars"]
    assert limit == DEFAULT_CONFIG["tool_output_max_chars"] == 40000
    shown = truncate_middle(text, limit, None)
    agent.journal(
        "tool_result",
        tool="bash",
        exit_code=rc,
        killed=killed,
        duration_s=round(elapsed, 1),
        chars=len(text),
        shown_chars=len(shown),
        limit=limit,
        output=str(path),
    )
    tail = (
        f"[killed after {timeout}s timeout]"
        if killed
        else f"[exit {rc}, {elapsed:.1f}s]"
    )
    return (shown.rstrip("\n") + "\n" if shown.strip() else "") + tail


original_usage = Chat.usage


def chat_usage(raw):
    """Gemini can exclude thinking from completion_tokens but include it in total."""
    usage = original_usage(raw)
    if raw.get("total_tokens") is not None and raw.get("prompt_tokens") is not None:
        # When completion_tokens already includes reasoning, do not add it again.
        usage["output_tokens"] = max(
            usage["output_tokens"], int(raw["total_tokens"]) - usage["input_tokens"]
        )
    return usage


original = Agent.journal


def observe(self, kind, **fields):
    original(self, kind, **fields)
    if kind in {"model_call", "tool_result", "compaction"}:
        row = {
            k: fields[k]
            for k in (
                "input_tokens",
                "cached_tokens",
                "output_tokens",
                "reasoning_tokens",
                "cache_write_tokens",
                "model",
                "status",
                "chars",
                "shown_chars",
                "limit",
                "exit_code",
                "duration_s",
            )
            if k in fields
        }
        row.update(ts=time.time(), event=kind)
        with Path(os.environ["PLE_COUNTERS"]).open("a") as f:
            f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    Chat.usage = staticmethod(chat_usage)
    Agent.tool_bash = remote_bash
    Agent.journal = observe
    raise SystemExit(main())
