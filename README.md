# PLE Freehand

One Freehand 0.1.5 session handles each task. The model uses Bash in the task container, with no access to the harness filesystem. The adapter passes through the original instruction and describes the current working directory and network isolation. When the evaluator advertises MCP servers, the adapter lists their names and routes Freehand MCP commands through TaskBridge. Ordinary commands run only in the task container.

The upstream agent owns its system prompt, loop, context management and 40,000-character middle truncation. The adapter omits links to local tool transcripts that the task shell cannot access. TaskBridge reserves up to 90 seconds for shutdown, reducing that reserve to at most one quarter of the remaining time for short tasks. A passive counter reconciles model-call events with the final usage report. Output accounting uses the larger of reported completion tokens and total tokens minus prompt tokens when both fields are available. This includes thinking tokens without adding them twice. There is no separate reviewer, repair pass, task-specific routing or access to earlier answers during a run.

## Running with the competition kit

Use the [official PLE Kit](https://github.com/google-research/ple) with Docker. Run these commands in the Kit checkout with this repository alongside it. The reference Kit revision is `40357c967e22240509792623c54ffd4a61e044d3`.

```sh
uv run python -m kit validate ../ple-freehand
uv run python -m kit artifacts ../ple-freehand
uv run python -m kit check ../ple-freehand
```

For the live check, supply `MODEL_PROXY_URL` and `MODEL_PROXY_KEY` outside this repository as described in the [model setup instructions](https://github.com/google-research/ple/blob/main/docs/models.md). This makes billable model calls. The Kit installs Python 3.12 and dependencies under /opt/harness. The server uses only per-task temporary storage. The evaluation target is Gemini 4 Neon with high reasoning effort through the OpenAI Chat Completions gateway. No credentials belong in this repository.

## Development evidence and provenance

The 29 public-task exports in `artifacts/` came from local runs of the single-session Freehand adapter with GPT-6.3 Astra high via the Responses API. They were exported with the official evaluator and assembled using the Kit import function. The local model judge where applicable was DeepSeek V4.1 Flash. These are not Neon scores. The development service ran separately from the evaluation checkout, so its manifest has no harness digest. The original manifest and output files are preserved. The packaged entry switches provider and model, uses the Kit environment and per-session storage, and makes task-advertised MCP servers available through the protocol. The development adapter exposed Bash alone. No performance gain is attributed to packaging or MCP access.

## Attribution

- [Microsoft Freehand](https://github.com/microsoft/FreeHand), freehand-ai 0.1.5, MIT. See [license](licenses/Freehand-MIT.txt) and [third-party notices](licenses/Freehand-third-party.md).
- [Google Research PLE](https://github.com/google-research/ple), Apache-2.0. The Kit supplies taskbridge.py and the serve.py launcher.
- The adapter code in harness.py and remote.py is distributed under [Apache-2.0](LICENSE). Task materials and generated artifacts remain subject to the applicable competition and third-party terms.
