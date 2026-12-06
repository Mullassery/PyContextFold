# Comparative retention study (2026-12-01)

This directory contains a **pinned, reproducible comparison** of PyContextFold,
Repomix and LLMLingua on the same six-file corpus. It measures both
**evidence retention** (are the facts still present?) and **answer-quality
retention** (can a local instruct model still answer pinned questions?).
The judge is a dev-only script; no inference feature was added to the library.

## Protocol

- Corpus: `corpus/` (Python, Markdown, log, JSON, YAML alert config) plus
  `corpus/ground_truth.json`. The corpus SHA-256 is recorded in
  `results/2026-12-01.json`.
- Baseline: the same files joined under `## filename` headers in a fenced block.
- Token counts: `tiktoken` with the `gpt-4o` encoding for every variant.
- `preserve_recall`: fraction of 23 literal evidence spans still present.
- `drop_retention`: mean fraction of repeated noise lines still present,
  counted relative to the baseline (5 `DEBUG heartbeat ok`, 3 `INFO health ok`).
- `evidence_score`: `preserve_recall - drop_retention` (higher is better).
- `reduction`: `1 - tokens_out / tokens_in` (positive means smaller).

Variants:

- `pycontextfold-safe`: `pack_repository(profile="safe")`, `.log` explicitly included.
- `pycontextfold-mapped`: per-file profiles (`logs` for `.log`,
  `documentation` for `.md`, `safe` otherwise, including `.yaml`/`.yml`
  config files), assembled with the same headers.
- `repomix-default`: `repomix --style plain --stdout --no-default-patterns`.
- `repomix-compress`: same plus `--compress --remove-comments`.
- `llmlingua-0.5`: `PromptCompressor(model_name="gpt2", device_map="cpu")`,
  per file, `rate=0.5`, instruction/question stripped from scored output.

## Measured results

Tools: PyContextFold 0.1.3, tiktoken 0.14.0, Repomix 0.5.0, LLMLingua 0.2.2,
torch 2.15.0. Machine: macOS arm64, Python 3.12. Full data:
`results/2026-12-01.json`.

| Variant | Tokens | Reduction | Preserve recall | Noise retention | Evidence score |
|---|---:|---:|---:|---:|---:|
| raw baseline | 843 | 0.0% | 1.000 | 1.000 | 0.000 |
| PyContextFold (`safe`) | 833 | 1.2% | 1.000 | 1.000 | 0.000 |
| PyContextFold (mapped profiles) | 759 | 10.0% | 1.000 | 0.367 | 0.633 |
| Repomix (default) | 1035 | -22.8% | 1.000 | 1.000 | 0.000 |
| Repomix (`--compress`) | 865 | -2.6% | 0.870 | 1.000 | -0.130 |
| LLMLingua 0.5 (gpt2) | 604 | 28.4% | 0.609 | 0.833 | -0.225 |

LLMLingua dropped 9 of 23 evidence spans, including `service.py`
constants/signatures/returns and `config.json` keys. Repomix `--compress`
dropped 3 spans from `service.py`. PyContextFold with mapped profiles kept all
23 spans while collapsing repeated log lines. The single `safe` profile also
kept all 23 spans but did not deduplicate logs, which is expected: log
collapsing is a property of the `logs` profile.

## Answer-quality retention (local judge)

`judge.py` feeds each tool's bundle to `Qwen/Qwen2.5-3B-Instruct` on CPU and
scores ten pinned questions against short reference answers.

- `fact_recall`: fraction of reference fact tokens present in the answer.
- `token_f1`: lexical F1 against the reference answer.

Full data: `results/2026-12-01-quality.json`.

| Variant | Mean fact recall | Mean token F1 |
|---|---:|---:|
| raw baseline | 1.000 | 0.410 |
| PyContextFold (`safe`) | 1.000 | 0.419 |
| PyContextFold (mapped profiles) | 1.000 | 0.342 |
| Repomix (default) | 1.000 | 0.366 |
| Repomix (`--compress`) | 0.960 | 0.349 |
| LLMLingua 0.5 (gpt2) | 0.600 | 0.237 |

LLMLingua missed facts on several questions (`UNKNOWN`/partial answers), and
Repomix `--compress` missed one fact. The other variants achieved full fact
recall on this pinned corpus. PyContextFold `safe` had the highest token F1;
mapped profiles kept all evidence but were more verbose in answers.

## Interpretation limits

- This is a **small, feature-dense corpus**; percentages are not general
  quality claims. Re-run with a larger pinned corpus before publishing ratios
  as a product claim.
- Evidence spans are literal substrings. Semantic paraphrase by an LLM
  compressor scores as a loss even if a downstream answer would be correct.
  Conversely, a span can survive while the surrounding meaning is damaged.
- Repomix's output contains its own file headers, hence negative reduction.
  That is a fair cost when packing a repo for an LLM, but it is not a
  compression ratio for file contents alone.
- LLMLingua uses a local `gpt2` proxy, not the model its authors recommend.
  Results are specific to that compressor and `rate=0.5`.
- The answer judge is **Qwen/Qwen2.5-3B-Instruct on CPU**, not a human or a
  frontier model. Ten pinned questions on a six-file corpus are still small.
  See `results/2026-12-01-quality.json` for every generated answer.

## Reproduce

```bash
python3.12 -m venv /tmp/pcf-compare
/tmp/pcf-compare/bin/pip install repomix==0.5.0 llmlingua==0.2.2 torch transformers
cd /path/to/PyContextFold
PYTHONPATH=src PATH="/tmp/pcf-compare/bin:$PATH" \
  /tmp/pcf-compare/bin/python benches/comparative/run.py \
  --out benches/comparative/results/2026-12-01.json \
  --dump-outputs /tmp/pcf-compare/outputs
PYTHONPATH=src /tmp/pcf-compare/bin/python benches/comparative/judge.py \
  --outputs /tmp/pcf-compare/outputs \
  --model Qwen/Qwen2.5-3B-Instruct \
  --out benches/comparative/results/2026-12-01-quality.json
```

No project runtime dependency was added. With the optional tools absent,
`run.py` records them as `unavailable` and still reports PyContextFold and the
baseline. `judge.py` downloads the small instruct model on first use and is
never imported by the library.
