# Batch routing

Use reviewed local input only. Each line is one JSON object of up to 64 KiB. Reuse existing files instead of echoing their contents to the agent. Use compact JSON on one line per job.

- A [derivation task](derive.md) requires acceptance checks. Default engine is SymPy. A task may explicitly set metadata.derivation_backend to sympy or cortex/v1. For unpinned derivation tasks use `--engine compare` to require both engines and matching model hashes. The two use shared verification. Different encodings require review even when mathematically equivalent.
- [PK](pk.md) schemas, [design](measurements.md) variables, [unit groups](groups.md) units, [clearance](clearance.md) rate_ratio and [Z3](infer.md) constraints select their respective tools. The engine flag applies only to derivation tasks. Missing backends remain errors.
- A run stores raw valid tasks and evidence locally. Do not commit the store. Only exact canonical duplicates within one invocation share outcomes, including failures. For a transient error retry in a fresh store.
- Read `sample_rows` first. Row numbers start at 1. Page distinct issues with `--after 0`, then supply the returned next_after until null. Inspect only relevant rows. A completed check may refute a claim. A verified equation may still have an unchecked Lean definition.
- Use `nsforge inspect --store run.sqlite3` for measured costs and versions. For the same workload and policy use `--against prior.sqlite3` or a trusted JSON summary from inspect to check decision drift. Check individual rows before drawing conclusions from aggregate differences. No automatic solver ranking.
