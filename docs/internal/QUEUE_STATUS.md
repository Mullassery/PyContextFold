# Queue status — 2026-12-01

This file records what was shipped, what is blocked/failed, and what is rejected for this repository. It complements `AUDIT_FINDINGS.md`.

## Shipped
- tiktoken/Hugging Face tokenizer adapters and deterministic repository packing (`pack_repository`).
- Comparative evidence-retention benchmark vs Repomix 0.5.0 and LLMLingua 0.2.2
  (local gpt2 proxy) on a pinned five-file corpus: `benches/comparative/`.
  Measured results: `benches/comparative/results/2026-12-01.json`.

## Blocked / failed
- Answer-quality retention judge vs LLMLingua/Repomix. Requires an external
  model/provider; repo policy excludes inference/routing features. The
  evidence-retention prerequisite is now published.

## Rejected / deferred
- Model inference/routing.

## Policy

Any future feature or upgrade must check `AUDIT_FINDINGS.md` and this file before implementation. A blocked item is retried only when its external dependency is available; a rejected item needs new user evidence or a design change to reopen.
