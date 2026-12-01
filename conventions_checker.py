#!/usr/bin/env python3
"""Conventions Checker — تدقيق اتفاقيات التطوير على محفظة المستودعات كاملة.

الأنماط المفحوصة مستمدة من اتفاقيات مستودع telegram-tools التي ثبتت فعاليتها
(دُمجت عبر PRs #22/#23/#24 بعد CI أخضر): الاختبارات offline، سجل تغييرات
Keep-a-Changelog، CI، و**تزامن الإصدار** (setup.py/pyproject مقابل __version__
— الانحراف الذي تكرر في telegram-tools مرتين وأصلح في 1.4.0 ثم 1.5.0).

الاستخدام:
    python conventions_checker.py --config config/repos.txt            # محلي
    python conventions_checker.py --local-root ~/github~ --json r.json
    python conventions_checker.py --remote --owner DrAbdulmalek         # GitHub API

رموز الخروج: 0 لا FAILs، 1 يوجد FAIL، 2 خطأ استخدام.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

VERSION_ASSIGN_RE = re.compile(r"""version\s*=\s*["']([^"']+)["']""")
DUNDER_VERSION_RE = re.compile(r"""__version__\s*=\s*["']([^"']+)["']""")
KEEP_A_CHANGELOG_RE = re.compile(r"^##\s*\[", re.MULTILINE)

FAIL, WARN, INFO, PASS = "FAIL", "WARN", "INFO", "PASS"


class RepoReport(dict):
    """تقرير مستودع واحد — dict قابل للتسلسل JSON مباشرة"""


def _first_dunder_version(root: Path) -> Optional[str]:
    """أول __version__ في حزمة المشروع (بحث محدود العمق عن الطرق الشائعة)"""
    candidates = []
    for layout in ("src", "."):
        pkg_dir = root / layout
        if pkg_dir.is_dir():
            candidates += list(pkg_dir.glob("*/__init__.py"))
    for init in candidates[:20]:
        try:
            m = DUNDER_VERSION_RE.search(init.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if m:
            return m.group(1)
    return None


def _declared_version(root: Path) -> Optional[str]:
    """النسخة المعلنة في setup.py ثم pyproject.toml (الأولوية للوجود)"""
    for fname in ("setup.py", "pyproject.toml"):
        f = root / fname
        if f.is_file():
            try:
                m = VERSION_ASSIGN_RE.search(f.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
            if m:
                return m.group(1)
    return None


def check_local_repo(root: Path) -> RepoReport:
    """كل الفحوص على نسخة محلية من المستودع"""
    rep = RepoReport(root=str(root), checks=[])
    c = rep["checks"]

    # C1: اختبارات
    has_tests = (root / "tests").is_dir() or list(root.glob("test_*.py"))
    c.append({"id": "tests", "status": PASS if has_tests else FAIL,
              "detail": "tests/ موجود" if has_tests else "لا مجلد tests ولا test_*.py"})

    # C2: CHANGELOG بنمط Keep a Changelog
    ch = root / "CHANGELOG.md"
    if not ch.is_file():
        c.append({"id": "changelog", "status": FAIL, "detail": "CHANGELOG.md غائب"})
    else:
        ok = bool(KEEP_A_CHANGELOG_RE.search(ch.read_text(encoding="utf-8", errors="replace")))
        c.append({"id": "changelog", "status": PASS if ok else WARN,
                  "detail": "نمط Keep a Changelog" if ok else "موجود بلا عناوين ## ["})

    # C3: CI
    wf = root / ".github" / "workflows"
    n_wf = len(list(wf.glob("*.yml"))) + len(list(wf.glob("*.yaml"))) if wf.is_dir() else 0
    c.append({"id": "ci", "status": PASS if n_wf else WARN,
              "detail": f"{n_wf} workflow" if n_wf else "لا .github/workflows"})

    # C4: تزامن الإصدار — الخطأ المكرر في telegram-tools مرتين
    declared, dunder = _declared_version(root), _first_dunder_version(root)
    if declared is None:
        c.append({"id": "version_sync", "status": INFO,
                  "detail": "لا setup.py ولا pyproject.toml — تخطّي"})
    elif dunder is None:
        c.append({"id": "version_sync", "status": INFO,
                  "detail": f"declared={declared}، لا __version__ في حزمة — تخطّي"})
    elif declared == dunder:
        c.append({"id": "version_sync", "status": PASS, "detail": f"{declared} متطابق"})
    else:
        c.append({"id": "version_sync", "status": FAIL,
                  "detail": f"انحراف: declared={declared} != __version__={dunder}"})

    # C5: SECURITY.md
    c.append({"id": "security", "status": PASS if (root / "SECURITY.md").is_file() else WARN,
              "detail": "موجود" if (root / "SECURITY.md").is_file() else "SECURITY.md غائب"})

    # C6: بوابة أسرار (pre-commit أو hook)
    has_gate = (root / ".pre-commit-config.yaml").is_file() or (root / ".git" / "hooks" / "pre-commit").exists()
    c.append({"id": "secret_gate", "status": PASS if has_gate else INFO,
              "detail": "pre-commit/hook موجود" if has_gate else "لا بوابة أسرار ظاهرة"})

    rep["fail_count"] = sum(1 for x in c if x["status"] == FAIL)
    rep["warn_count"] = sum(1 for x in c if x["status"] == WARN)
    return rep


def check_remote_repo(tree_api_json: dict, name: str) -> RepoReport:
    """فحوص البنية فقط من شجرة GitHub API (بدون تزامن الإصدار — يتطلب محلياً)"""
    paths = {t["path"] for t in tree_api_json.get("tree", []) if t.get("type") == "blob"}
    c = [
        {"id": "tests", "status": PASS if any(p.startswith("tests/") or p.startswith("test_") for p in paths) else FAIL,
         "detail": "tests/ موجود" if any(p.startswith("tests/") for p in paths) else "لا اختبارات ظاهرة"},
        {"id": "changelog", "status": PASS if "CHANGELOG.md" in paths else FAIL,
         "detail": "موجود" if "CHANGELOG.md" in paths else "CHANGELOG.md غائب"},
        {"id": "ci", "status": PASS if any(p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml")) for p in paths) else WARN,
         "detail": "workflow موجود" if any(p.startswith(".github/workflows/") for p in paths) else "لا workflows"},
        {"id": "security", "status": PASS if "SECURITY.md" in paths else WARN,
         "detail": "موجود" if "SECURITY.md" in paths else "SECURITY.md غائب"},
        {"id": "version_sync", "status": INFO, "detail": "يتطلب نسخة محلية — تخطّي في الوضع البعيد"},
    ]
    rep = RepoReport(repo=name, checks=c)
    rep["fail_count"] = sum(1 for x in c if x["status"] == FAIL)
    rep["warn_count"] = sum(1 for x in c if x["status"] == WARN)
    return rep


def load_repos_config(path: Path) -> List[dict]:
    """قراءة config/repos.txt: name|local_path|url|branch"""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("|")
        if len(parts) >= 2:
            rows.append({"name": parts[0].strip(), "local_path": parts[1].strip()})
    return rows


def audit_local(root_path: Path) -> dict:
    if not (root_path / ".git").is_dir():
        return {"skipped": True, "reason": "ليس مستودع git"}
    return dict(check_local_repo(root_path))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default="config/repos.txt")
    ap.add_argument("--local-root", default=None, help="يتجاوز جذر ~/github~ في الإعدادات")
    ap.add_argument("--json", dest="json_out", default=None)
    ap.add_argument("--only", help="قائمة أسماء مفصولة بفواصل لتقييد التدقيق")
    args = ap.parse_args(argv)

    config_path = Path(args.config)
    if not config_path.is_file():
        print(f"error: لا ملف إعدادات عند {config_path}", file=sys.stderr)
        return 2
    repos = load_repos_config(config_path)
    if args.only:
        wanted = {x.strip() for x in args.only.split(",")}
        repos = [r for r in repos if r["name"] in wanted]

    reports = []
    for row in repos:
        local = Path(args.local_root) if args.local_root else Path(row["local_path"]).expanduser()
        target = local / row["name"] if args.local_root else local
        rep = audit_local(target)
        rep.setdefault("repo", row["name"])
        reports.append(rep)

    fails = sum(1 for r in reports if not r.get("skipped") and r.get("fail_count"))
    audited = [r for r in reports if not r.get("skipped")]
    summary = {"audited": len(audited), "skipped": len(reports) - len(audited),
               "repos_with_fail": fails}
    print(json.dumps({"summary": summary, "reports": reports}, ensure_ascii=False, indent=1))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps({"summary": summary, "reports": reports}, ensure_ascii=False, indent=1),
            encoding="utf-8")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
