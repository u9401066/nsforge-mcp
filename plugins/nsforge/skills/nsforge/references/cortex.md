# Choose an algebra engine

For one scalar target occurring once under arithmetic, a prepared Node 26.13+ host can use the bundled `scripts/nsforge_discovery/cortex.mts` with its locked npm dependencies. No Python runs on that path. Example stdin:

```json
{"schema":"nsforge.equation/v1","inputs":{"rate":"1/h","amount":"mg"},"output":"flow","requires":[[">",["input","amount"],["int",0]]],"equation":["=",["result"],["*",["input","rate"],["input","amount"]]]}
```

Run `node "$SKILL_DIR/scripts/nsforge_discovery/cortex.mts"`. Treat its output as an unchecked candidate. Inspect the original equation, requires and solve record. For verification using the CLI derive or MCP task_run, send the ordinary DTS with `metadata.derivation_backend` set to `cortex/v1` and explicit acceptance checks. The server must have this backend configured. Failure or unsupported branches should be reported. Never replace an unavailable engine silently. For other tasks use the default SymPy workflow. For ODE parameter uniqueness check structural identifiability separately.
