"""اختبارات مدقق اتفاقيات المحفظة — offline بالكامل (شجرات مستودعات وهمية)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from conventions_checker import (
    FAIL,
    PASS,
    WARN,
    audit_local,
    check_local_repo,
    check_remote_repo,
    load_repos_config,
)


def _mk_good_repo(base: Path) -> Path:
    """مستودع يستوفي الاتفاقات (نمط telegram-tools)"""
    r = base / "good"
    (r / "src" / "goodpkg").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "tests" / "test_x.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    (r / "CHANGELOG.md").write_text("# Changelog\n\n## [1.0.0] — 2026-01-01\n", encoding="utf-8")
    (r / ".github" / "workflows").mkdir(parents=True)
    (r / ".github" / "workflows" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    (r / "setup.py").write_text('setup(name="x", version="1.0.0")\n', encoding="utf-8")
    (r / "src" / "goodpkg" / "__init__.py").write_text('__version__ = "1.0.0"\n', encoding="utf-8")
    (r / "SECURITY.md").write_text("# Security\n", encoding="utf-8")
    (r / ".pre-commit-config.yaml").write_text("repos: []\n", encoding="utf-8")
    (r / ".git").mkdir()
    return r


def test_good_repo_all_pass(tmp_path):
    rep = check_local_repo(_mk_good_repo(tmp_path))
    statuses = {c["id"]: c["status"] for c in rep["checks"]}
    assert statuses["tests"] == PASS
    assert statuses["changelog"] == PASS
    assert statuses["ci"] == PASS
    assert statuses["version_sync"] == PASS
    assert statuses["security"] == PASS
    assert rep["fail_count"] == 0 and rep["warn_count"] == 0


def test_version_drift_detected(tmp_path):
    """الخطأ الذي تكرر في telegram-tools مرتين — يجب أن يُكشف FAIL"""
    r = _mk_good_repo(tmp_path / "d")
    (r / "setup.py").write_text('setup(name="x", version="1.2.1")\n', encoding="utf-8")
    (r / "src" / "goodpkg" / "__init__.py").write_text('__version__ = "1.5.0"\n', encoding="utf-8")
    rep = check_local_repo(r)
    vs = next(c for c in rep["checks"] if c["id"] == "version_sync")
    assert vs["status"] == FAIL and "1.2.1" in vs["detail"] and "1.5.0" in vs["detail"]
    assert rep["fail_count"] == 1


def test_missing_tests_and_changelog_fail(tmp_path):
    r = tmp_path / "bad"
    r.mkdir()
    (r / ".git").mkdir()
    rep = audit_local(r)
    assert not rep.get("skipped")
    checks = {c["id"]: c["status"] for c in rep["checks"]}
    assert checks["tests"] == FAIL and checks["changelog"] == FAIL


def test_changelog_without_keep_a_changelog_warns(tmp_path):
    r = _mk_good_repo(tmp_path / "w")
    (r / "CHANGELOG.md").write_text("بعض الملاحظات فقط بلا عناوين إصدارات", encoding="utf-8")
    rep = check_local_repo(r)
    ch = next(c for c in rep["checks"] if c["id"] == "changelog")
    assert ch["status"] == WARN


def test_remote_tree_checks(tmp_path):
    tree = {"tree": [
        {"path": "tests/test_a.py", "type": "blob"},
        {"path": "CHANGELOG.md", "type": "blob"},
        {"path": ".github/workflows/ci.yml", "type": "blob"},
        {"path": "SECURITY.md", "type": "blob"},
    ]}
    rep = check_remote_repo(tree, "demo")
    statuses = {c["id"]: c["status"] for c in rep["checks"]}
    assert statuses["tests"] == PASS and statuses["changelog"] == PASS
    assert statuses["version_sync"] != FAIL  # يتطلب محلياً — INFO فقط

    tree_bad = {"tree": [{"path": "README.md", "type": "blob"}]}
    rep2 = check_remote_repo(tree_bad, "thin")
    assert {c["id"]: c["status"] for c in rep2["checks"]}["tests"] == FAIL


def test_repos_config_parsing(tmp_path):
    cfg = tmp_path / "repos.txt"
    cfg.write_text(
        "# تعليق\n\n"
        "alpha|~/github~/alpha|https://github.com/o/alpha.git|main\n"
        "beta|/abs/path/beta|https://github.com/o/beta.git|main\n",
        encoding="utf-8")
    rows = load_repos_config(cfg)
    assert [r["name"] for r in rows] == ["alpha", "beta"]
    assert rows[0]["local_path"] == "~/github~/alpha"


def test_audit_local_skips_non_git(tmp_path):
    rep = audit_local(tmp_path)
    assert rep.get("skipped") and "git" in rep.get("reason", "")
