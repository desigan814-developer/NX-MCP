# Python NXOpen REPL Backend

Use this mode only when the workspace contains the debugger assets or the user explicitly requests live snippet debugging.

## Required files

- `nx_debugger/server.py` — runs inside NX through Tools → Journal → Play.
- `nx_debugger/eval.py` — runs from the VS Code terminal and sends snippets.

Do not invent or rewrite these files. If they are absent, report that the Python backend is unavailable.

## Lifecycle

1. Ensure the server is played inside NX and shows its ready status.
2. Auto-detect a working Python launcher: workspace virtual environment, Windows `py`, `python`, or `python3`.
3. Ping before execution.
4. Send a focused snippet with `--file` or `--code`.
5. Read structured `ok`, `stdout`, and `error` output.
6. Use `--reset` between unrelated experiments.
7. Use `--screenshot` when visual state matters.
8. Use `--stop` when finished so NX returns to normal.

Default to the configured port, commonly `127.0.0.1:5601`; honor `NX_REPL_PORT` and an explicit client port. Do not assume a port when the workspace configuration says otherwise.

## Debugging rules

- Execute on NX's main thread through the server.
- Use the pre-seeded `theSession`, `theUF`, and `NXOpen` objects when available.
- Keep snippets short and diagnostic.
- Do not put project-specific logic into generic server/client files.
- Preserve tracebacks for recovery classification.
- Reset persistent state when a failure may be caused by stale variables.
- Convert validated Python experiments into version-checked C# NXOpen/UF implementations for reusable automation.
