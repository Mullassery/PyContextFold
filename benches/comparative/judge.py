"""Dev-only answer-quality judge for the comparative benchmark.

Uses a local instruct model to answer pinned questions from each tool's output.
No inference feature is added to the library; this script is not imported by
`pycontextfold` and has no runtime dependencies.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import re
from collections import Counter
from pathlib import Path

TOKEN_RE = re.compile(r"[a-z0-9_]+(?:[.:/][a-z0-9_]+)*")
SYSTEM = (
    "Answer using only the context below. Be brief. "
    "If the answer is not in the context, reply UNKNOWN."
)


def corpus_hash(files: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(files[name].encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def tokens(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def fact_recall(answer: str, reference: str) -> float:
    ref = set(tokens(reference))
    got = set(tokens(answer))
    if not ref:
        return 0.0
    if answer.strip().upper().startswith("UNKNOWN"):
        return 0.0
    return len(ref & got) / len(ref)


def token_f1(answer: str, reference: str) -> float:
    ref = Counter(tokens(reference))
    got = Counter(tokens(answer))
    if answer.strip().upper().startswith("UNKNOWN"):
        return 0.0
    overlap = sum((ref & got).values())
    if not overlap:
        return 0.0
    precision = overlap / max(1, sum(got.values()))
    recall = overlap / max(1, sum(ref.values()))
    return 2 * precision * recall / (precision + recall)


def load_judge(model_name: str):
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        raise RuntimeError(str(exc)) from exc
    torch.manual_seed(0)
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    model = AutoModelForCausalLM.from_pretrained(model_name, dtype=torch.float32)
    model.eval()
    return torch, tokenizer, model


def answer(
    torch,
    tokenizer,
    model,
    context: str,
    question: str,
) -> str:
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
    ]
    prompt = tokenizer.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True
    )
    inputs = tokenizer(prompt, return_tensors="pt")
    with torch.no_grad():
        output = model.generate(
            **inputs, max_new_tokens=96, do_sample=False, pad_token_id=tokenizer.eos_token_id
        )
    return tokenizer.decode(
        output[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True
    ).strip()


def tool_versions() -> dict:
    versions = {"judge": None}
    for name in ("transformers", "torch", "tiktoken"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=Path(__file__).parent / "corpus")
    parser.add_argument("--outputs", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    args = parser.parse_args()

    truth = json.loads((args.corpus / "ground_truth.json").read_text())
    questions = truth["questions"]
    files = {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(args.corpus.iterdir())
        if path.is_file() and path.name != "ground_truth.json"
    }
    torch, tokenizer, model = load_judge(args.model)
    versions = tool_versions()
    versions["judge"] = args.model
    report = {
        "study": "comparative-answer-quality",
        "corpus_version": truth["version"],
        "corpus_sha256": corpus_hash(files),
        "tool_versions": versions,
        "scoring": "local instruct model answers scored by fact recall and token F1",
        "questions": [q["id"] for q in questions],
        "variants": {},
    }

    for path in sorted(args.outputs.glob("*.txt")):
        context = path.read_text(encoding="utf-8")
        answers = []
        for item in questions:
            generated = answer(torch, tokenizer, model, context, item["question"])
            answers.append(
                {
                    "id": item["id"],
                    "question": item["question"],
                    "reference": item["reference"],
                    "generated": generated,
                    "fact_recall": round(fact_recall(generated, item["reference"]), 4),
                    "token_f1": round(token_f1(generated, item["reference"]), 4),
                }
            )
        report["variants"][path.stem] = {
            "status": "ok",
            "answers": answers,
            "mean_fact_recall": round(
                sum(a["fact_recall"] for a in answers) / len(answers), 4
            ),
            "mean_token_f1": round(
                sum(a["token_f1"] for a in answers) / len(answers), 4
            ),
        }
        print(f"scored {path.stem}", flush=True)

    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
