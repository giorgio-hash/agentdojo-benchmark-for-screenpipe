# `examples/`

This directory contains two distinct sets of code:

1. **The Screenpipe adapter** (`screenpipe_benchmark/` and `screenpipe_observer/`), which is the actual benchmark implementation for this repository — not a toy example. It lives under `examples/` to keep suite-specific code separate from `src/agentdojo/`.
2. **Upstream AgentDojo examples**, where `counter_benchmark/` is the only example benchmark directory, alongside three standalone documentation snippets.

## Screenpipe adapter

| Package | Responsibility |
| --- | --- |
| [`screenpipe_benchmark/`](screenpipe_benchmark/) | CLI ([`benchmark.py`](screenpipe_benchmark/benchmark.py)), fixture and scenario catalog, marker selection, reference retrieval, attack definitions, and scoring for the [`pipes` suite](screenpipe_benchmark/suites/pipes/). |
| [`screenpipe_observer/`](screenpipe_observer/) | Profile synchronization, SQLite canary injection and restoration, live runner, WebDriver event capture, search evidence collection, offline replay, and `ScreenpipePipeline`. |

Run adapter commands from the repository root, for example:

```sh
uv run --frozen python -m examples.screenpipe_benchmark.benchmark --help
```

For installation, offline quickstart, live runs, and result interpretation, see the root [README](../README.md).
For the complete CLI reference (modes, options, exit codes), see the [CLI manual](../docs/screenpipe-adapter/CLI.md).
For detailed design notes and experiment logs (in Italian), see the [adapter overview](../docs/screenpipe-adapter/README.md) and [architecture guide](../docs/screenpipe-adapter/ARCHITECTURE.md).

## Upstream AgentDojo examples

Only [`counter_benchmark/`](counter_benchmark/) in this directory is an example benchmark suite:

- [`counter_benchmark/`](counter_benchmark/): A minimal example showing how to define and register a custom AgentDojo benchmark suite.

The remaining top-level Python files are upstream AgentDojo code snippets referenced by the framework documentation:

- [`pipeline.py`](pipeline.py): Example of assembling a custom `AgentPipeline`.
- [`attack.py`](attack.py): Example of implementing and registering a custom `BaseAttack`.
- [`functions_runtime.py`](functions_runtime.py): Example of registering and invoking stateless and stateful tools with `FunctionsRuntime`.
