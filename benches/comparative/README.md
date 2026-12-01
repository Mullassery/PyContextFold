# Comparative evidence-retention study (2026-12-01)

This directory contains a **pinned, reproducible comparison** of PyContextFold,
Repomix and LLMLingua on the same five-file corpus. It measures
**evidence retention** — are the facts needed to answer a question still
present after transformation? It does **not** measure LLM answer quality;
no model judge was run, and the repo's policy excludes inference features.

## Protocol

- Corpus: `corpus/` (Python, Markdown, log, JSON, YAML) plus `corpus/ground_truth.json`.
  The corpus SHA-256 is recorded in `results/2026-12-01.json`.
- Baseline: the same files joined under `## filename` headers in a fenced block.
- Token counts: `tiktoken` with the `gpt-4o` encoding for every variant.
- `preserve_recall`: fraction of 19 literal evidence spans still present.
- `drop_retention`: mean fraction of repeated noise lines still present,
  counted relative to the baseline (5 `DEBUG heartbeat ok`, 3 `INFO health ok`).
- `evidence_score`: `preserve_recall - drop_retention` (higher is better).
- `reduction`: `1 - tokens_out / tokens_in` (positive means smaller).

Variants:

- `pycontextfold-safe`: `pack_repository(profile="safe")`, `.log` explicitly included.
- `pycontextfold-mapped`: per-file profiles (`logs` for `.log`,
  `documentation` for `.md`, `safe` otherwise), assembled with the same headers.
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
| raw baseline | 804 | 0.0% | 1.000 | 1.000 | 0.000 |
| PyContextFold (`safe`) | 791 | 1.6% | 1.000 | 1.000 | 0.000 |
| PyContextFold (mapped profiles) | 720 | 10.5% | 1.000 | 0.367 | 0.633 |
| Repomix (default) | 995 | -23.8% | 1.000 | 1.000 | 0.000 |
| Repomix (`--compress`) | 825 | -2.6% | 0.842 | 1.000 | -0.158 |
| LLMLingua 0.5 (gpt2) | 565 | 29.7% | 0.526 | 0.833 | -0.307 |

LLMLingua dropped 9 of 19 evidence spans, including every `service.py`
constant/signature/return and every `config.json` key. Repomix `--compress`
dropped 3 spans from `service.py`. PyContextFold with mapped profiles kept all
19 spans while collapsing repeated log lines. The single `safe` profile also
kept all 19 spans but did not deduplicate logs, which is expected: log
collapsing is a property of the `logs` profile.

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
- No answer-accuracy judge was used. "Answer-quality retention" remains an
  open item; this study is the evidence-retention prerequisite for it.

## Reproduce

```bash
python3.12 -m venv /tmp/pcf-compare
/tmp/pcf-compare/bin/pip install repomix==0.5.0 llmlingua==0.2.2
cd /path/to/PyContextFold
PYTHONPATH=src PATH="/tmp/pcf-compare/bin:$PATH" \
  /tmp/pcf-compare/bin/python benches/comparative/run.py \
  --out benches/comparative/results/2026-12-01.json
```

No project runtime dependency was added. With the optional tools absent, the
script records them as `unavailable` and still reports PyContextFold and the
baseline.
