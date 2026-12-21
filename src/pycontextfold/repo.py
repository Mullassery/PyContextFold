"""Repository packing mode: fold a whole repository into an LLM-ready bundle.

Deterministic and local-first. Files are discovered with gitignore(5) rules,
folded through the same Rust profiles as single-file folding, and emitted as a
Markdown bundle plus a machine-readable manifest with byte/token counts.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import fold_file
from .tokenizers import TokenizerUnavailable, tokenizer_for

DEFAULT_IGNORES = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "target",
    "dist",
    "build",
}

TEXT_SUFFIXES = {
    ".py",
    ".pyi",
    ".rs",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".go",
    ".java",
    ".kt",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".cs",
    ".rb",
    ".php",
    ".swift",
    ".md",
    ".rst",
    ".txt",
    ".toml",
    ".yaml",
    ".yml",
    ".json",
    ".sql",
    ".sh",
    ".css",
    ".html",
    ".xml",
    ".ini",
    ".cfg",
    ".conf",
}


@dataclass
class PackedFile:
    path: str
    bytes_in: int
    bytes_out: int
    tokens_out: int | None
    folded: bool


@dataclass
class RepoPack:
    root: str
    files: list[PackedFile] = field(default_factory=list)
    bundle: str = ""
    manifest: str = ""

    @property
    def total_tokens(self) -> int:
        return sum(f.tokens_out or 0 for f in self.files)

    def to_dict(self) -> dict:
        return {
            "root": self.root,
            "files": [f.__dict__ for f in self.files],
            "total_tokens": self.total_tokens,
            "bytes_in": sum(f.bytes_in for f in self.files),
            "bytes_out": sum(f.bytes_out for f in self.files),
        }


@dataclass(frozen=True)
class _Rule:
    regex: re.Pattern[str]
    negate: bool
    dir_only: bool


def _glob_to_regex(glob: str) -> str:
    """Translate one gitignore glob (no leading/trailing slash) to a regex body."""
    out: list[str] = []
    i, n = 0, len(glob)
    while i < n:
        if glob.startswith("**/", i) and (i == 0 or glob[i - 1] == "/"):
            out.append("(?:.*/)?")
            i += 3
        elif glob.startswith("**", i) and i + 2 == n and (i == 0 or glob[i - 1] == "/"):
            out.append(".*")
            i += 2
        elif glob[i] == "*":
            out.append("[^/]*")
            i += 1
        elif glob[i] == "?":
            out.append("[^/]")
            i += 1
        elif glob[i] == "[":
            # A "]" straight after "[" or "[!" is a literal member of the class.
            first = i + 2 if glob[i + 1 : i + 2] in ("!", "^") else i + 1
            close = glob.find("]", first + 1)
            if close == -1:
                out.append(re.escape("["))
                i += 1
                continue
            body = glob[i + 1 : close]
            if body[:1] == "!":
                body = "^" + body[1:]
            out.append("[" + body.replace("\\", "\\\\") + "]")
            i = close + 1
        elif glob[i] == "\\" and i + 1 < n:
            out.append(re.escape(glob[i + 1]))
            i += 2
        else:
            out.append(re.escape(glob[i]))
            i += 1
    return "".join(out)


def _compile_rule(line: str, base: str) -> _Rule | None:
    """Compile one ignore-file line declared in directory ``base`` ("" = root).

    Follows gitignore(5): ``!`` re-includes, a trailing ``/`` matches
    directories only, a ``/`` anywhere else anchors the pattern to ``base``,
    and ``**`` spans directories.
    """
    line = line.rstrip("\n").rstrip("\r")
    stripped = line.rstrip(" ")
    if stripped.endswith("\\") and len(line) > len(stripped):
        stripped += " "
    pattern = stripped
    if not pattern or pattern.startswith("#"):
        return None
    negate = pattern.startswith("!")
    if negate or pattern.startswith(("\\#", "\\!")):
        pattern = pattern[1:]
    dir_only = pattern.endswith("/")
    pattern = pattern.rstrip("/")
    if not pattern:
        return None
    anchored = "/" in pattern
    pattern = pattern.lstrip("/")
    prefix = re.escape(base + "/") if base else ""
    body = _glob_to_regex(pattern)
    if not anchored:
        body = "(?:.*/)?" + body
    return _Rule(re.compile(f"^{prefix}{body}$", re.DOTALL), negate, dir_only)


def _compile_rules(lines: Iterable[str], base: str) -> list[_Rule]:
    rules = []
    for line in lines:
        rule = _compile_rule(line, base)
        if rule is not None:
            rules.append(rule)
    return rules


def _ignored(rel: str, is_dir: bool, rules: list[_Rule]) -> bool:
    """Last matching rule wins, as in git."""
    ignored = False
    for rule in rules:
        if rule.dir_only and not is_dir:
            continue
        if rule.regex.match(rel):
            ignored = not rule.negate
    return ignored


def _read_rules(directory: Path, base: str, ignore_files: Iterable[str]) -> list[_Rule]:
    rules: list[_Rule] = []
    for name in ignore_files:
        path = directory / name
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            rules.extend(_compile_rules(text.splitlines(), base))
    return rules


def _discover(
    root: Path, ignore_files: Iterable[str], extra_ignores: Iterable[str]
) -> list[Path]:
    """Walk ``root`` and return the files that no ignore rule excludes.

    Ignored directories are pruned, so (as in git) nothing beneath an
    excluded directory can be re-included. Ignore files found in
    subdirectories apply to that subtree, after the rules of their parents.
    """
    ignore_files = tuple(ignore_files)
    extra = _compile_rules(extra_ignores, "")
    rules_for: dict[str, list[_Rule]] = {
        "": _read_rules(root, "", ignore_files) + extra
    }
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        base = current.relative_to(root).as_posix()
        base = "" if base == "." else base
        rules = rules_for.pop(base)
        kept = []
        for name in sorted(dirnames):
            if name in DEFAULT_IGNORES:
                continue
            rel = f"{base}/{name}" if base else name
            if _ignored(rel, True, rules):
                continue
            kept.append(name)
            rules_for[rel] = rules + _read_rules(current / name, rel, ignore_files)
        dirnames[:] = kept
        for name in filenames:
            rel = f"{base}/{name}" if base else name
            if not _ignored(rel, False, rules):
                found.append(current / name)
    return sorted(found)


def pack_repository(
    root: str | Path,
    *,
    profile: str = "safe",
    model: str = "gpt-4o",
    tokenizer=None,
    include_suffixes: Iterable[str] | None = None,
    extra_ignores: Iterable[str] = (),
    ignore_files: Iterable[str] = (".gitignore", ".contextfoldignore"),
    max_file_bytes: int = 1_000_000,
) -> RepoPack:
    root = Path(root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)
    suffixes = set(include_suffixes or TEXT_SUFFIXES)
    tok = None
    if tokenizer is not None:
        tok = tokenizer
    else:
        try:
            tok = tokenizer_for(model)
        except (ImportError, KeyError, OSError, ValueError, TokenizerUnavailable):
            tok = None

    packed: list[PackedFile] = []
    sections: list[str] = [f"# Repository: {root.name}\n"]
    for path in _discover(root, ignore_files, extra_ignores):
        if not path.is_file():
            continue
        rel = PurePosixPath(path.relative_to(root).as_posix())
        if path.suffix.lower() not in suffixes:
            continue
        try:
            if path.stat().st_size > max_file_bytes:
                continue
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        result = fold_file(str(path), profile=profile)
        folded = result.output
        tokens = tok.count(folded) if tok is not None else None
        packed.append(
            PackedFile(
                path=str(rel),
                bytes_in=len(raw),
                bytes_out=len(folded.encode("utf-8")),
                tokens_out=tokens,
                folded=folded != text,
            )
        )
        sections.append(f"## {rel}\n\n````text\n{folded.rstrip()}\n````\n")

    manifest_lines = ["# ContextFold manifest", ""]
    for item in packed:
        tokens = item.tokens_out if item.tokens_out is not None else "unknown"
        manifest_lines.append(
            f"- {item.path}: {item.bytes_in} -> {item.bytes_out} bytes, tokens={tokens}"
        )
    return RepoPack(
        root=str(root),
        files=packed,
        bundle="\n".join(sections),
        manifest="\n".join(manifest_lines) + "\n",
    )


def write_pack(
    pack: RepoPack, output: str | Path, manifest: str | Path | None = None
) -> None:
    output = Path(output)
    output.write_text(pack.bundle, encoding="utf-8")
    if manifest:
        Path(manifest).write_text(pack.manifest, encoding="utf-8")


__all__ = ["PackedFile", "RepoPack", "pack_repository", "write_pack"]
