# Queue status — 2026-12-01

This file records what was shipped, what is blocked/failed, and what is rejected for this repository. It complements `AUDIT_FINDINGS.md`.

## Shipped
- tiktoken/Hugging Face tokenizer adapters and deterministic repository packing (`pack_repository`).
- Comparative evidence-retention benchmark vs Repomix 0.5.0 and LLMLingua 0.2.2
  (local gpt2 proxy) on a pinned six-file corpus: `benches/comparative/`.
  Measured results: `benches/comparative/results/2026-12-01.json`.
- Answer-quality retention judge using a local `Qwen/Qwen2.5-3B-Instruct`
  proxy (dev-only script, not a library feature), ten pinned questions:
  `benches/comparative/results/2026-12-01-quality.json`.

## Blocked / failed
- None currently. Validation of the published proxy judge with a human or
  frontier model, and a larger corpus, remains deferred.

## Rejected / deferred
- Model inference/routing.

## Policy

Any future feature or upgrade must check `AUDIT_FINDINGS.md` and this file before implementation. A blocked item is retried only when its external dependency is available; a rejected item needs new user evidence or a design change to reopen.
