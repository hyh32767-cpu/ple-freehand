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

## Development runs and the packaged entry

We ran all 29 public tasks with GPT-6.3 Astra at high reasoning effort through the Responses API. DeepSeek V4.1 Flash served as the local judge where model grading applied. We exported the results with the official evaluator and assembled `artifacts/` using the Kit import function. The reported development scores cover these local runs. We have no 29-task score for Gemini 4 Neon.

The development adapter exposed only Bash. The task environments advertised an MCP server on 12 of the 29 tasks, but the development runs used no MCP tools. The packaged entry uses the Kit gateway and temporary session storage. When a task advertises an MCP server, the adapter adds instructions to the solver prompt and forwards explicit `freehand mcp` commands through TaskBridge. We have not measured the effect of this change.

## Kit warnings

### Missing harness digest

We connected the evaluator to a separately running development service with `--url`. As a result, [the export manifest](artifacts/manifest.json) records `null` for both `harness.tree` and `harness.commit`. We left those fields unchanged. We compared all 619 committed files under `artifacts/` with the archived development exports by relative path and SHA-256. Every file matched. This verifies the exported files, but it cannot establish that the packaged harness generated them.

### Wiki.js certificate material in task snapshots

The Kit flags possible API credentials in four `wiki_dump.sql` files. These are database snapshots of the tasks' Wiki.js instances. The flagged PEM private keys belong to the application certificate records in `public.settings` under `certs`. We supplied no model API credentials to these databases.

The affected tasks are `backfeed-energization-reply`, `permission-to-operate-memo`, `pre-application-capacity-response` and `solar-witness-test-package`. The grader reads the exported application state, so we kept the snapshots as exported. Treat the certificate material as confined to the benchmark environment. Never reuse it in a deployed service.

## Attribution

- [Microsoft Freehand](https://github.com/microsoft/FreeHand), freehand-ai 0.1.5, MIT. See [license](licenses/Freehand-MIT.txt) and [third-party notices](licenses/Freehand-third-party.md).
- [Google Research PLE](https://github.com/google-research/ple), Apache-2.0. The Kit supplies taskbridge.py and the serve.py launcher.
- The adapter code in harness.py and remote.py is distributed under [Apache-2.0](LICENSE). Task materials and generated artifacts remain subject to the applicable competition and third-party terms.
