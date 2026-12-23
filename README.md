# PyContextFold

<!-- badges:start -->
[![PyPI Version](https://img.shields.io/pypi/v/pycontextfold?logo=pypi&logoColor=white)](https://pypi.org/project/pycontextfold/)
[![PyPI Downloads](https://img.shields.io/pypi/dm/pycontextfold?label=downloads%2Fmonth&logo=pypi&logoColor=white)](https://pypistats.org/packages/pycontextfold)
[![Python Versions](https://img.shields.io/pypi/pyversions/pycontextfold?logo=python&logoColor=white)](https://pypi.org/project/pycontextfold/)
[![License](https://img.shields.io/github/license/Mullassery/PyContextFold)](https://github.com/Mullassery/PyContextFold/blob/main/LICENSE)

[![CI](https://github.com/Mullassery/PyContextFold/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Mullassery/PyContextFold/actions/workflows/tests.yml)

[![GitHub Stars](https://img.shields.io/github/stars/Mullassery/PyContextFold?style=social)](https://github.com/Mullassery/PyContextFold/stargazers)
[![GitHub Forks](https://img.shields.io/github/forks/Mullassery/PyContextFold?style=social)](https://github.com/Mullassery/PyContextFold/forks)
[![Last Commit](https://img.shields.io/github/last-commit/Mullassery/PyContextFold)](https://github.com/Mullassery/PyContextFold/commits/main)
[![Open Issues](https://img.shields.io/github/issues/Mullassery/PyContextFold)](https://github.com/Mullassery/PyContextFold/issues)
<!-- badges:end -->

**A Python library for structure-aware context optimization for LLM consumption.**

PyContextFold shrinks source code, technical documentation, logs and structured
text before you send them to an LLM — cutting token cost while keeping every
transformation explicit, configurable and reportable. It is a local-first
`pip install` with a fast, deterministic Rust core underneath, and it never
sends your content anywhere.

It is a *transformation engine for content you already have* — not an inference
orchestrator, retrieval engine, token-counting library, PDF processor, or agent
framework.

## What is tested

**Well**: automated tests run the real code, including failures, against the real database or service it needs. **Partly**: only some paths are tested, or a local stand-in replaces the outside service. **No**: no automated test runs it. Try anything not marked **Well** with your own setup before you rely on it.

| Area | Tested | How | Not tested |
|---|---|---|---|
| Folding, token budgets, profiles | **Well** | 47 Rust tests, and Python tests | No known gap |
| Packing a repository | **Well** | Python tests | Very large repositories |
| Token counters | **Partly** | The default one | Each optional counter |
| Benchmark tool | **Partly** | Python tests with a small fixed collection | Your own data |

Last checked: 2026-12-23.

## Install

```bash
pip install pycontextfold
```

Requires Python ≥ 3.10 (the wheel is built `abi3-py310`). The core, the CLI and
the offline benchmark need nothing else. Optional ecosystem adapters activate
when their project is importable; install them individually, e.g.
`pip install "pycontextfold[tokens]"`, `[pdf]`, `[agents]`, or `[ecosystem]` for
all of them.

## Quick start

```python
import pycontextfold as pcf

result = pcf.fold(source, profile="safe", path="app.py")
print(result.output)                       # transformed text
print(result.report.detected_language)     # "python"
print(result.report.reduction_ratio)       # e.g. 0.19
print(result.report.syntax_valid)          # True
print(result.report.to_dict())             # serialisable report
```

Fold a file without ever modifying it:

```python
result = pcf.fold_file("app.py", profile="code-review")
open("app.folded.py", "w").write(result.output)
```

Introspection and full control:

```python
pcf.profiles()                  # ['budgeted', 'code-review', ...]
pcf.profile_info("safe")        # {name, description, loss, ...}
pcf.supported_languages()       # [...]
pcf.detect_language("fn main() {}", path="a.rs")   # "rust"

# Typed request object with budgets, protection and a caller-supplied tokenizer
req = pcf.FoldRequest(
    source,
    profile="budgeted",
    language="python",
    budget_bytes=4096,
    protected_ranges=[(0, 128)],          # keep the license header
    protected_line_markers=["contextfold:keep"],
)
res = pcf.Engine().fold_request(req)
```

Errors are typed — `UnknownProfileError`, `InvalidConfigError`,
`BudgetNotMetError` — all subclasses of `ContextFoldError`.

## What it owns (and what it deliberately does not)

**Owns:** content-aware parsing, structural transformations, redundancy
reduction, configurable preservation policies, budget-constrained folding,
validation of transformed output, and transformation reports.

**Does not own** (and never re-implements, imports, or depends on): provider
tokenization/cost (PyTokenCalc), context discovery/retrieval (PyStreamMCP),
inference orchestration (PyInferenceManager), PDF extraction (PyStreamPDF),
vector retrieval evaluation (PyVectorHound), agent tracing (PyAgentHound), or
OpenAnchor's token-intelligence middleware. Stable *interfaces* are exposed for
optional integration, but there are no cross-repository dependencies.

## Guarantees

- **Deterministic.** The same input, profile, engine version and registry
  produce byte-identical output.
- **Conservative by default.** The `safe` profile never removes executable
  statements, imports, conditions or error handling.
- **Honest about loss.** Lossy rules are labelled in the report. The engine
  **never claims semantic equivalence** — only, optionally, syntactic validity.
- **Local-first.** No network access. Source content is never logged by default.
- **Non-destructive.** Inputs are never overwritten unless you explicitly opt in.

## Profiles

| Profile          | Lossy | Summary |
|------------------|:-----:|---------|
| `safe`           | no    | Remove comments, collapse blank-line runs, trim trailing whitespace. Never removes code, imports, conditions or error handling. Docstrings preserved. |
| `code-review`    | no    | Preserve implementation logic **and** comments/docstrings; whitespace-only normalisation. |
| `interface-only` | yes   | Keep imports, declarations, signatures and docstrings; replace function bodies with valid placeholders. |
| `documentation`  | yes   | Reduce redundant Markdown/prose; preserve headings, code fences, links and normative keywords. |
| `logs`           | yes   | Collapse consecutive duplicate log events, retaining configured counts. |
| `budgeted`       | yes   | Aggressive deterministic ordering to reach a size/token budget. |

Profiles are versioned (`PROFILE_SCHEMA_VERSION`, surfaced in every report).
See [`docs/PROFILES.md`](docs/PROFILES.md) for per-profile guarantees.

## Token budgets

PyContextFold accepts a **target budget**. Built-in optional adapters map
common models to real tokenizers, or you can supply any object implementing
`count(text) -> int` / `name`:

```bash
pip install "pycontextfold[tiktoken]"   # OpenAI models
pip install "pycontextfold[hf]"         # Hugging Face tokenizers
```

```python
import pycontextfold as pcf

result = pcf.fold_with_model(source, model="gpt-4o", budget_tokens=500)
print(result.report.to_dict()["budget"])  # exact_tokens=True, tokenizer=...
```

Or use the lower-level request object with a custom tokenizer:

```python
class MyTokenizer:
    name = "my-tok"
    def count(self, text: str) -> int:
        ...

req = pcf.FoldRequest(source, profile="budgeted",
                      budget_tokens=500, tokenizer=MyTokenizer())
res = pcf.Engine().fold_request(req)
```

When a budget cannot be met under the configured loss policy, the report
contains `warnings: ["budget_not_met"]`; the engine does not silently drop code.

## Repository packing

Fold a whole repository into one LLM-ready bundle with ignore rules, a
deterministic manifest and token counts:

```python
import pycontextfold as pcf

pack = pcf.pack_repository(".", profile="safe", model="gpt-4o")
pcf.write_pack(pack, "context.md", "context.manifest.txt")
print(len(pack.files), pack.total_tokens)
```

Discovery skips VCS/build/dependency directories, honors `.gitignore` and
`.contextfoldignore`, ignores binary/oversized files, and folds each text file
through the same Rust profiles as single-file folding. The bundle and manifest
are byte-identical across runs for the same input.

## Benchmarking (offline, dependency-light)

The `pycontextfold.bench` subpackage measures the trade-offs of folding: how much
is removed (size/character/token reduction) versus how much matters (ground-truth
preservation). It runs with nothing else installed and never touches the network.

```python
from pycontextfold import bench

ds = bench.dataset.synthetic_dataset()
reg = bench.adapters.default_registry()
adapter = reg.get("contextfold")

for doc in ds:
    result = adapter.optimize(bench.OptimizationRequest(doc, method="safe"))
    metrics = bench.metrics.document_metrics(doc, result, ds.ground_truth_for(doc.id))
    print(doc.id, {m.name: round(m.value, 3) for m in metrics if m.available})
```

Optional ecosystem adapters (PyTokenCalc, PyStreamPDF, PyVectorHound, ...) are
capability-declared and imported lazily; a requested-but-missing capability is
reported as *unavailable* rather than silently substituted. See
[`docs/ROADMAP.md`](docs/ROADMAP.md) and
[`docs/ECOSYSTEM_ASSESSMENT.md`](docs/ECOSYSTEM_ASSESSMENT.md).

Run a whole experiment and emit a single-file HTML report (no CDN, fully
offline):

```python
from pycontextfold import bench

run = bench.run_experiment(
    bench.dataset.synthetic_dataset(),
    bench.ExperimentConfig(name="demo", dataset="synthetic",
                           adapters=("baseline", "contextfold")),
)
bench.write_report(run, "report.html")   # self-contained, deterministic
```

There is also a CLI (offline, stdlib only):

```bash
pycontextfold-bench adapters                                  # list + availability
pycontextfold-bench run --config exp.json --report report.html
pycontextfold-bench run --config exp.json --gate              # exit 1 on gate failure
pycontextfold-bench report run.json --out report.html
```

Gates turn a run into a regression check — an aggregated metric below its
threshold, or an unavailable metric, fails the run.

## Command-line tool (optional)

Installing the package gives you the Python library. The repository also ships a
standalone `contextfold` CLI and a Rust library for non-Python use:

```bash
cargo install --path crates/contextfold-cli
echo 'print("hi")  # comment' | contextfold -p safe
contextfold app.py -p safe --report report.json
```

## Architecture

```
src/pycontextfold       Python package (public, typed API)
src/pycontextfold/bench offline benchmarking platform (adapters, runner, report, gates, CLI)
crates/
  contextfold-core      transformation pipeline (no Tree-sitter)
  contextfold-parsers   Tree-sitter integration + format detection
  contextfold-cli       standalone CLI
  contextfold-py        PyO3 bindings (module: pycontextfold._core)
tests/                  Python + preservation/integration tests
tests/bench             benchmarking platform tests
crates/*/tests          Rust unit/integration tests
benches/                reproducible benchmarks
docs/                   architecture, profiles, guarantees, limitations
```

Python is the primary interface; the Rust core exists for speed, memory safety
and determinism. See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Known issues and deferred work

**Blocked / failed:**
- None currently. Comparative evidence and answer-quality retention vs
  Repomix/LLMLingua are published in
  [`benches/comparative/`](benches/comparative/README.md) using a local judge.
  Validation with a human/frontier-model judge and a larger corpus is deferred.

**Rejected / deferred:**
- Model inference/routing.

Full shipped/blocked/rejected detail: [`docs/internal/QUEUE_STATUS.md`](docs/internal/QUEUE_STATUS.md).

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- [`docs/PROFILES.md`](docs/PROFILES.md)
- [`docs/GUARANTEES.md`](docs/GUARANTEES.md)
- [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md)
- [`docs/INTEGRATIONS.md`](docs/INTEGRATIONS.md)
- [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md)
- [`docs/BENCHMARKING.md`](docs/BENCHMARKING.md)
- [`docs/ECOSYSTEM_ASSESSMENT.md`](docs/ECOSYSTEM_ASSESSMENT.md)
- [`docs/BENCH_ADAPTERS.md`](docs/BENCH_ADAPTERS.md) — real vs fake adapter coverage
- [`docs/ROADMAP.md`](docs/ROADMAP.md)

## Part of LLM Tooling & Intelligence

PyContextFold is one of ten tools in the [LLM Tooling & Intelligence](https://github.com/Mullassery#llm-tooling--intelligence) family. Each tool runs on its own and owns one job. Shared contracts between them are being added; this section says plainly which connections exist today and which are planned.

| Layer | Repo | Owns |
|---|---|---|
| Core infrastructure | [PyTokenCalc](https://github.com/Mullassery/PyTokenCalc) | Token counts, the price list, usage reconciliation |
|  | [PyInferenceManager](https://github.com/Mullassery/PyInferenceManager) | Routing model calls across hosted and local providers |
|  | [OpenAnchor](https://github.com/Mullassery/OpenAnchor) | Attributing token usage and cost inside your app |
|  | [PyStreamAI](https://github.com/Mullassery/PyStreamAI) | Serving and deploying your own models |
| Context engineering | **PyContextFold** (this repo) | Folding content to fit a token budget, with loss labels |
|  | [PyStreamMCP](https://github.com/Mullassery/PyStreamMCP) | Query planning and source discovery for agents |
|  | [PyStreamPDF](https://github.com/Mullassery/PyStreamPDF) | Turning PDFs into token-budgeted chunks |
| RAG intelligence | [PyVectorHound](https://github.com/Mullassery/PyVectorHound) | Why retrieval is weak |
| Agent observability | [PyAgentHound](https://github.com/Mullassery/PyAgentHound) | Why an agent run failed |
| Applied AI | [PyInterviewBot](https://github.com/Mullassery/PyInterviewBot) | Voice AI interviews on local models |

### What this repo owns

**Owns**

- Shrinking content to fit a token budget, with every loss labelled
- Repository packing
- The `context-chunk.v1` record format

**Does not own** (and who does)

- Parsing PDFs: [PyStreamPDF](https://github.com/Mullassery/PyStreamPDF)
- Deciding which sources to fetch: [PyStreamMCP](https://github.com/Mullassery/PyStreamMCP)
- Token counting: [PyTokenCalc](https://github.com/Mullassery/PyTokenCalc)
- Judging retrieval quality: [PyVectorHound](https://github.com/Mullassery/PyVectorHound)

**Overlaps still in the code** (to be handed to the owner)

- `tokenizers.py` calls tiktoken and Hugging Face directly: to count through [PyTokenCalc](https://github.com/Mullassery/PyTokenCalc) when installed

Where this repo's code still overlaps another tool's job, the owner's version is the reference and this repo will delegate to it.

### Works with today

- Optional benchmark adapters for all nine other family members (`pycontextfold[tokens]`, `[pdf]`, `[agents]`, `[retrieval]`, `[inference]`). Today these are the only code that imports the whole family.

### Planned family integrations

- Own the family's `context-chunk.v1` record (source, text, token count, tokenizer, producer, loss label, PII flags), produced by [PyStreamPDF](https://github.com/Mullassery/PyStreamPDF), PyContextFold and [PyStreamMCP](https://github.com/Mullassery/PyStreamMCP) and consumed by [PyVectorHound](https://github.com/Mullassery/PyVectorHound) and [PyInferenceManager](https://github.com/Mullassery/PyInferenceManager).
- Count tokens through [PyTokenCalc](https://github.com/Mullassery/PyTokenCalc) when installed.
- Turn the benchmark adapters into a family CI job that runs PDF → chunk → fold → infer → usage → trace.

### Privacy, PII and consent

- A stateless transform: it stores nothing between runs.
- Planned: carry the PII flags of `context-chunk.v1` (set with [PyPrivacyCore](https://github.com/Mullassery/PyPrivacyCore)'s PII detection) through folding, so a folded chunk still says whether it held personal data.
- The family's privacy plumbing is planned to use [PyConsent](https://github.com/Mullassery/PyConsent) (consent decisions), [PyPrivacyCore](https://github.com/Mullassery/PyPrivacyCore) (PII detection and redaction, records of processing, retention, DPIA screening) and [PyDSR](https://github.com/Mullassery/PyDSR) (access and erasure requests), shared with the MarTech tools.

[Browse all projects →](https://github.com/Mullassery)

## License

Apache-2.0.
