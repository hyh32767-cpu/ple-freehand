"""Run a single isolated Freehand session through the PLE gateway."""

import json
import os
import sys
import tempfile
from pathlib import Path

import taskbridge

HERE = Path(__file__).resolve().parent
USAGE = ("input_tokens", "cached_tokens", "output_tokens")


def prompt(session):
    text = f"Your bash tool executes in the isolated task container. Its starting working directory is {session.workdir}. The task has no internet access.\n\n"
    if session.mcp_servers:
        from freehand.mcp import note

        text += note([s["name"] for s in session.mcp_servers], "freehand mcp")
        text += "\nRun each MCP command by itself, without pipes or redirections.\n\n"
    return text + session.instruction


def child_env(work, session, relay):
    # Only the model client in this container receives gateway settings.
    # The evaluator starts the shell separately in the isolated task container.
    env = {
        k: os.environ[k]
        for k in (
            "PATH",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "NO_PROXY",
            "SSL_CERT_FILE",
            "MODEL_API_KEY",
        )
        if k in os.environ
    }
    env.update(
        HOME=work,
        FREEHAND_HOME=str(Path(work) / ".freehand"),
        PYTHONUNBUFFERED="1",
        LANG="C.UTF-8",
        PLE_COUNTERS=str(Path(work) / "calls.jsonl"),
        PLE_MCP=json.dumps(
            {s["name"]: relay.mcp_url(s["name"]) for s in session.mcp_servers}
        ),
    )
    return relay.env(env)


def usage_events(path, result):
    totals = dict.fromkeys(USAGE, 0)
    calls = []
    if path.exists():
        with path.open(encoding="utf-8") as events:
            for line in events:
                if not line.endswith("\n"):  # process stopped during final write
                    break
                row = json.loads(line)
                if row["event"] == "model_call":
                    call = {k: int(row.get(k) or 0) for k in USAGE}
                    calls.append(call)
                    for k in USAGE:
                        totals[k] += call[k]
    actual = result.get("usage") or {}
    # Journal events and the final report describe the same calls.
    remainder = {k: max(0, int(actual.get(k) or 0) - totals[k]) for k in USAGE}
    if any(remainder.values()):
        calls.append(remainder)
    return calls


async def solve(session):
    model = os.environ["MODEL_NAME"]
    if not os.environ.get("MODEL_API_KEY"):
        raise RuntimeError("Missing model gateway credential")
    args = [
        sys.executable,
        "-B",
        str(HERE / "remote.py"),
        "--provider",
        "openai-chat",
        "--api-base",
        os.environ["MODEL_BASE_URL"],
        "--api-key-env",
        "MODEL_API_KEY",
        "--model",
        model,
        "--effort",
        "high",
        "--json",
        "-p",
        "-",
    ]
    result = {}

    async def on_line(line):
        nonlocal result
        event = json.loads(line)
        if event.get("type") == "result":
            result = event

    with tempfile.TemporaryDirectory(prefix="freehand-ple-") as work:
        async with taskbridge.Relay(session) as relay:
            env = child_env(work, session, relay)
            finished = await taskbridge.run_process(
                args,
                session,
                env=env,
                cwd=work,
                stdin=prompt(session).encode(),
                on_line=on_line,
                stop_before_sec=90,
                log_prefix="freehand: ",
            )
        calls = usage_events(Path(env["PLE_COUNTERS"]), result)
    status = result.get("status", "timeout" if finished.stopped else "no_result")
    print(
        "Freehand",
        model,
        status,
        "calls",
        len(calls),
        "exit",
        finished.code,
        flush=True,
    )
    for usage in calls:
        await session.usage(
            model,
            input_tokens=usage["input_tokens"],
            output_tokens=usage["output_tokens"],
            cache_read_tokens=usage["cached_tokens"],
        )
    if not result and not finished.stopped:
        raise RuntimeError("Freehand exited without a result")
    return str(result.get("summary") or "") if status == "done" else ""
