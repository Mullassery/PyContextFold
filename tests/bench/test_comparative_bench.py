"""Regression tests for the pinned comparative benchmark.

The bench is a dev-only script, but its profile mapping must stay in sync with
the profiles the core actually exposes, otherwise the documented reproduce
command fails with ``UnknownProfileError``.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pycontextfold as pcf

BENCH_DIR = Path(__file__).resolve().parents[2] / "benches" / "comparative"
CORPUS_DIR = BENCH_DIR / "corpus"


def _load_run_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location("comparative_run", BENCH_DIR / "run.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_suffix_profiles_reference_builtin_profiles() -> None:
    run = _load_run_module()
    known = set(pcf.profiles())
    unknown = {
        suffix: profile
        for suffix, profile in run.SUFFIX_PROFILES.items()
        if profile not in known
    }
    assert not unknown, f"SUFFIX_PROFILES references unknown profiles: {unknown}"


def test_pcf_mapped_runs_on_pinned_corpus() -> None:
    run = _load_run_module()
    files = {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(CORPUS_DIR.iterdir())
        if path.is_file() and path.name != "ground_truth.json"
    }

    output = run.pcf_mapped(files)

    assert output
    assert "## deploy.yaml" in output
