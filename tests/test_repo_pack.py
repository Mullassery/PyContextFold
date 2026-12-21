"""Repository packing tests on a synthetic tree."""

from __future__ import annotations

from pathlib import Path

import pycontextfold as pcf


def _repo(tmp_path: Path) -> Path:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "app.py").write_text("# c\ndef add(a, b):\n    return a + b\n")
    (tmp_path / "README.md").write_text("# Demo\n\nSome docs.\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.js").write_text("ignored")
    (tmp_path / "binary.bin").write_bytes(b"\x00\x01")
    (tmp_path / ".gitignore").write_text("*.log\n")
    (tmp_path / "debug.log").write_text("ignored")
    return tmp_path


def test_pack_discovers_text_and_respects_ignores(tmp_path):
    root = _repo(tmp_path)
    pack = pcf.pack_repository(root, profile="safe", model="gpt-4o")
    paths = {f.path for f in pack.files}
    assert "pkg/app.py" in paths
    assert "README.md" in paths
    assert "node_modules/x.js" not in paths
    assert "debug.log" not in paths
    assert "binary.bin" not in paths
    assert "def add" in pack.bundle


def test_pack_is_deterministic(tmp_path):
    root = _repo(tmp_path)
    a = pcf.pack_repository(root, profile="safe")
    b = pcf.pack_repository(root, profile="safe")
    assert a.bundle == b.bundle
    assert [f.path for f in a.files] == [f.path for f in b.files]


def test_write_pack(tmp_path):
    pack = pcf.pack_repository(_repo(tmp_path), profile="safe")
    out = tmp_path / "bundle.md"
    manifest = tmp_path / "manifest.txt"
    pcf.write_pack(pack, out, manifest)
    assert "def add" in out.read_text()
    assert "pkg/app.py" in manifest.read_text()


def test_pack_without_tokenizer_still_packs(tmp_path, monkeypatch):
    from pycontextfold import repo, tokenizers

    def unavailable(*args, **kwargs):
        raise tokenizers.TokenizerUnavailable("no tokenizer installed")

    monkeypatch.setattr(repo, "tokenizer_for", unavailable)
    pack = pcf.pack_repository(_repo(tmp_path), profile="safe", model="gpt-4o")
    assert "pkg/app.py" in {f.path for f in pack.files}
    assert all(f.tokens_out is None for f in pack.files)
    assert "tokens=unknown" in pack.manifest


def _paths(root: Path) -> set[str]:
    return {f.path for f in pcf.pack_repository(root, profile="safe").files}


def test_gitignore_directory_anchored_and_globstar_patterns(tmp_path):
    files = {
        "secrets/prod.yaml": "token: x",
        "app/secrets/dev.yaml": "token: y",
        "private/a/b/key.txt": "k",
        "local.yaml": "root only",
        "app/local.yaml": "kept: anchored rule is root-only",
        "docs/build/out.md": "x",
        "logs/keep.md": "kept",
        "logs/drop.txt": "dropped",
        "pkg/app.py": "x = 1\n",
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    (tmp_path / ".gitignore").write_text(
        "# comment\nsecrets/\nprivate/**\n/local.yaml\ndocs/**/out.md\nlogs/*\n!logs/keep.md\n"
    )
    assert _paths(tmp_path) == {"pkg/app.py", "app/local.yaml", "logs/keep.md"}


def test_nested_gitignore_applies_to_its_subtree(tmp_path):
    (tmp_path / "svc" / "conf").mkdir(parents=True)
    (tmp_path / "svc" / ".gitignore").write_text("*.yaml\n/conf/\n")
    (tmp_path / "svc" / "a.yaml").write_text("x")
    (tmp_path / "svc" / "conf" / "c.md").write_text("x")
    (tmp_path / "svc" / "main.py").write_text("x = 1\n")
    (tmp_path / "top.yaml").write_text("kept: outside svc")
    assert _paths(tmp_path) == {"svc/main.py", "top.yaml"}


def test_files_under_an_ignored_directory_cannot_be_reincluded(tmp_path):
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "prod.yaml").write_text("x")
    (tmp_path / ".gitignore").write_text("secrets/\n!secrets/prod.yaml\n")
    assert _paths(tmp_path) == set()


def test_dir_only_rule_does_not_match_a_file(tmp_path):
    (tmp_path / "notes.md").write_text("x")
    (tmp_path / ".gitignore").write_text("notes.md/\n")
    assert _paths(tmp_path) == {"notes.md"}


def test_extra_ignores_use_the_same_rules(tmp_path):
    (tmp_path / "vendor" / "x").mkdir(parents=True)
    (tmp_path / "vendor" / "x" / "lib.py").write_text("x = 1\n")
    (tmp_path / "main.py").write_text("x = 1\n")
    pack = pcf.pack_repository(tmp_path, profile="safe", extra_ignores=["vendor/"])
    assert {f.path for f in pack.files} == {"main.py"}
