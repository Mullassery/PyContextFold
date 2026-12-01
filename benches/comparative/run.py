"""Reproducible comparative evidence-retention study for PyContextFold.

Optional tools are detected at runtime. Missing tools are reported as
unavailable; no substitute results are synthesized.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pycontextfold as pcf
from pycontextfold.repo import TEXT_SUFFIXES

SUFFIX_PROFILES = {
    ".md": "documentation",
    ".log": "logs",
    ".yaml": "config",
    ".yml": "config",
}

TOOL_ERRORS = (
    OSError,
    RuntimeError,
    ValueError,
    TypeError,
    KeyError,
    ImportError,
    TimeoutError,
    subprocess.SubprocessError,
)


def corpus_hash(files: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(files[name].encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def count_tokens(text: str, encoding) -> int | None:
    if encoding is None:
        return None
    return len(encoding.encode(text))


def score_output(
    output: str, baseline: str, truth: dict, in_tokens: int | None, encoding
) -> dict:
    out_tokens = count_tokens(output, encoding)
    preserve = truth["must_preserve"]
    drop = truth["must_drop"]
    kept = [span for span in preserve if span in output]
    retention = []
    for span in drop:
        before = baseline.count(span)
        after = output.count(span)
        retention.append(min(1.0, after / before) if before else 0.0)
    leakage = sum(retention) / len(retention) if retention else 0.0
    result = {
        "preserve_total": len(preserve),
        "preserve_kept": len(kept),
        "preserve_recall": round(len(kept) / len(preserve), 4) if preserve else None,
        "drop_total": len(drop),
        "drop_retention": round(leakage, 4),
        "missing_spans": [span for span in preserve if span not in output],
        "drop_counts_before": {span: baseline.count(span) for span in drop},
        "drop_counts_after": {span: output.count(span) for span in drop},
        "tokens_in": in_tokens,
        "tokens_out": out_tokens,
    }
    recall = result["preserve_recall"]
    if recall is not None:
        result["reduction"] = (
            round(1 - out_tokens / in_tokens, 4)
            if in_tokens and out_tokens is not None
            else None
        )
        result["evidence_score"] = round(recall - leakage, 4)
    return result


def baseline_bundle(files: dict[str, str]) -> str:
    parts = []
    for name in sorted(files):
        if name == "ground_truth.json":
            continue
        parts.append(f"## {name}\n\n```\n{files[name].rstrip()}\n```\n")
    return "\n".join(parts)


def pcf_safe(root: Path) -> str:
    return pcf.pack_repository(
        root,
        profile="safe",
        model="gpt-4o",
        include_suffixes=set(TEXT_SUFFIXES) | {".log"},
        extra_ignores=("ground_truth.json",),
    ).bundle


def pcf_mapped(files: dict[str, str]) -> str:
    parts = []
    for name in sorted(files):
        if name == "ground_truth.json":
            continue
        profile = SUFFIX_PROFILES.get(Path(name).suffix, "safe")
        folded = pcf.fold(files[name], profile=profile, path=name).output
        parts.append(f"## {name}\n\n```\n{folded.rstrip()}\n```\n")
    return "\n".join(parts)


def run_repomix(root: Path, extra: tuple[str, ...]) -> str:
    cmd = [
        shutil.which("repomix") or "repomix",
        str(root),
        "--style",
        "plain",
        "--stdout",
        "--quiet",
        "--no-security-check",
        "--no-git-sort-by-changes",
        "--no-default-patterns",
        "--no-file-summary",
        "--no-directory-structure",
        "--token-count-encoding",
        "gpt-4o",
        "--ignore",
        "ground_truth.json",
        *extra,
    ]
    proc = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"exit {proc.returncode}")
    return proc.stdout


def run_llmlingua(files: dict[str, str], rate: float) -> str:
    try:
        import torch
        from llmlingua import PromptCompressor
    except ImportError as exc:
        raise RuntimeError(str(exc)) from exc
    torch.manual_seed(0)
    compressor = PromptCompressor(model_name="gpt2", device_map="cpu")
    instruction = "Preserve functions, errors, configuration values and rollback steps."
    question = "What are the key functions, errors, config values and rollback commands?"
    parts = []
    for name in sorted(files):
        result = compressor.compress_prompt(
            context=[files[name]],
            instruction=instruction,
            question=question,
            rate=rate,
        )
        compressed = result["compressed_prompt"]
        compressed = compressed.replace(instruction, "").replace(question, "")
        parts.append(f"## {name}\n\n```\n{compressed.rstrip()}\n```\n")
    return "\n".join(parts)


def tool_versions() -> dict:
    versions = {"pycontextfold": getattr(pcf, "__version__", "unknown")}
    for name in ("tiktoken", "llmlingua", "torch", "repomix"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=Path(__file__).parent / "corpus")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--rate", type=float, default=0.5)
    parser.add_argument("--skip-slow", action="store_true")
    parser.add_argument("--dump-outputs", type=Path)
    args = parser.parse_args()

    truth_doc = json.loads((args.corpus / "ground_truth.json").read_text())
    truth = {
        "must_preserve": [
            span
            for doc in truth_doc["documents"].values()
            for span in doc["must_preserve"]
        ],
        "must_drop": [
            span
            for doc in truth_doc["documents"].values()
            for span in doc["must_drop"]
        ],
    }
    files = {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(args.corpus.iterdir())
        if path.is_file() and path.name != "ground_truth.json"
    }

    encoding = None
    try:
        import tiktoken

        encoding = tiktoken.encoding_for_model("gpt-4o")
    except (ImportError, KeyError):
        pass

    raw = baseline_bundle(files)
    in_tokens = count_tokens(raw, encoding)
    report = {
        "study": "comparative-evidence-retention",
        "corpus_version": truth_doc["version"],
        "corpus_sha256": corpus_hash(files),
        "tokenizer": "tiktoken:gpt-4o" if encoding else None,
        "tool_versions": tool_versions(),
        "rate": args.rate,
        "variants": {},
    }

    variants: dict[str, str | tuple[str, ...] | None] = {
        "raw-baseline": raw,
        "pycontextfold-safe": pcf_safe(args.corpus),
        "pycontextfold-mapped": pcf_mapped(files),
        "repomix-default": None,
        "repomix-compress": None,
        "llmlingua-0.5": None,
    }
    if shutil.which("repomix"):
        variants["repomix-default"] = ("default", ())
        variants["repomix-compress"] = ("compress", ("--compress", "--remove-comments"))
    if not args.skip_slow and importlib.util.find_spec("llmlingua"):
        variants["llmlingua-0.5"] = ("llmlingua", args.rate)

    for name, value in variants.items():
        try:
            if value is None:
                raise RuntimeError("tool not installed")
            if name.startswith("repomix-"):
                output = run_repomix(args.corpus, value[1])
            elif name.startswith("llmlingua-"):
                output = run_llmlingua(files, value[1])
            else:
                output = value
            if args.dump_outputs:
                args.dump_outputs.mkdir(parents=True, exist_ok=True)
                (args.dump_outputs / f"{name}.txt").write_text(output, encoding="utf-8")
            report["variants"][name] = {
                "status": "ok",
                **score_output(output, raw, truth, in_tokens, encoding),
            }
        except TOOL_ERRORS as exc:
            report["variants"][name] = {
                "status": "unavailable",
                "reason": f"{type(exc).__name__}: {exc}",
            }

    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
