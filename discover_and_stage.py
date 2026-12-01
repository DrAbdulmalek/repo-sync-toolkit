
from dataclasses import dataclass, asdict
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys


DEFAULT_SCAN_ROOTS: list[Path] = [
    Path.home() / "Desktop",
    Path.home() / "Documents",
    Path.home() / "Downloads",
    Path.home() / "projects",
    Path.home() / "Projects",
    Path.home() / "src",
]

IGNORED_DIRS: set[str] = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "venv",
    ".venv",
    "env",
    "node_modules",
    "dist",
    "build",
    ".cache",
}

IGNORED_ARCHIVE_EXTENSIONS: set[str] = {
    ".zip",
    ".bundle",
    ".git.bundle",
    ".tar",
    ".tar.gz",
    ".tgz",
    ".tar.bz2",
    ".tbz2",
    ".tar.xz",
    ".txz",
    ".gz",
    ".bz2",
    ".xz",
    ".7z",
    ".rar",
}


@dataclass
class MatchCandidate:
    source_path: str
    target_repo: str
    target_path: str
    kind: str  # "repo_dir" أو "file"
    action: str  # "new_file", "updated_file", "identical_skip", "conflict_skip"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def is_ignored_archive(path: Path) -> bool:
    name_low = path.name.lower()
    if path.suffix.lower() in IGNORED_ARCHIVE_EXTENSIONS:
        return True
    return any(name_low.endswith(ext) for ext in IGNORED_ARCHIVE_EXTENSIONS)


def discover_target_repos(github_root: Path) -> dict[str, Path]:
    """يعيد قاموساً يربط اسم المستودع (بأحرف صغيرة) بمساره داخل /home/xorthomson/02_Projects/GitHub/."""
    repos: dict[str, Path] = {}
    if not github_root.exists() or not github_root.is_dir():
        return repos
    for child in sorted(github_root.iterdir(), key=lambda p: p.name.lower()):
        if child.is_dir() and not child.name.startswith("."):
            repos[child.name.lower()] = child.resolve()
    return repos


def guess_repo_for_name(name: str, repo_names: list[str]) -> str | None:
    low = name.lower()
    if low in repo_names:
        return low
    for rname in repo_names:
        clean_token = rname.replace("-", "").replace("_", "")
        clean_cand = low.replace("-", "").replace("_", "")
        if len(clean_token) >= 5 and clean_token in clean_cand:
            return rname
    return None


def classify_file_transfer(src_file: Path, dst_file: Path) -> str:
    if not dst_file.exists():
        return "new_file"
    if dst_file.is_dir():
        return "conflict_skip"
    if sha256_file(src_file) == sha256_file(dst_file):
        return "identical_skip"
    return "updated_file"


def scan_candidates(github_root: Path, scan_roots: list[Path]) -> list[MatchCandidate]:
    repos_map = discover_target_repos(github_root)
    repo_names = list(repos_map.keys())
    candidates: list[MatchCandidate] = []
    seen_sources: set[Path] = set()

    for root in scan_roots:
        resolved_root = root.resolve()
        if not resolved_root.exists() or not resolved_root.is_dir():
            continue
        if resolved_root == github_root.resolve():
            continue

        for item in sorted(resolved_root.iterdir(), key=lambda p: p.name.lower()):
            if item.name in IGNORED_DIRS or item.name.startswith("."):
                continue
            resolved_item = item.resolve()
            if resolved_item in seen_sources or resolved_item == github_root.resolve():
                continue

            if item.is_file() and is_ignored_archive(item):
                continue

            matched_repo_key = guess_repo_for_name(item.name, repo_names)
            if not matched_repo_key:
                continue

            target_repo_dir = repos_map[matched_repo_key]
            seen_sources.add(resolved_item)

            if item.is_dir():
                for sub_file in sorted(item.rglob("*")):
                    if any(part in IGNORED_DIRS for part in sub_file.parts):
                        continue
                    if not sub_file.is_file() or sub_file.is_symlink():
                        continue
                    if is_ignored_archive(sub_file):
                        continue
                    rel = sub_file.relative_to(item)
                    dst_file = target_repo_dir / rel
                    action = classify_file_transfer(sub_file, dst_file)
                    candidates.append(
                        MatchCandidate(
                            source_path=str(sub_file),
                            target_repo=matched_repo_key,
                            target_path=str(dst_file),
                            kind="repo_dir",
                            action=action,
                        )
                    )
            elif item.is_file() and not item.is_symlink():
                dst_file = target_repo_dir / item.name
                action = classify_file_transfer(item, dst_file)
                candidates.append(
                    MatchCandidate(
                        source_path=str(item),
                        target_repo=matched_repo_key,
                        target_path=str(dst_file),
                        kind="file",
                        action=action,
                    )
                )

    return candidates


def execute_transfer(candidates: list[MatchCandidate], dry_run: bool, stage_dir: Path | None) -> dict:
    copied = 0
    skipped = 0
    for c in candidates:
        if c.action in ("identical_skip", "conflict_skip"):
            skipped += 1
            continue
        src = Path(c.source_path)
        dst = (stage_dir / c.target_repo / Path(c.target_path).name) if stage_dir else Path(c.target_path)
        if dry_run:
            print(f"[Dry-Run] ({c.action}) {src} -> {dst}")
            copied += 1
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print(f"[Copied] ({c.action}) {src} -> {dst}")
        copied += 1
    return {"copied_or_planned": copied, "skipped": skipped}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="اكتشاف المستودعات والملفات المتفرقة ومطابقتها مع مستودعات GitHub المحلية بأمان."
    )
    parser.add_argument(
        "--github-root",
        type=Path,
        default=Path("/home/xorthomson/02_Projects/GitHub"),
        help="مسار مجلد المستودعات الهدف.",
    )
    parser.add_argument(
        "--scan-roots",
        type=Path,
        nargs="*",
        default=None,
        help="مسارات إضافية لفحص الملفات والمستودعات المتفرقة.",
    )
    parser.add_argument(
        "--stage-dir",
        type=Path,
        default=None,
        help="مجلد تجميع مؤقت اختياري للمراجعة قبل النسخ المباشر إلى المستودعات.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="تنفيذ النسخ فعلياً (الافتراضي هو dry-run للمعاينة فقط).",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=None,
        help="حفظ تقرير المطابقة الكامل بصيغة JSON.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    scan_roots = args.scan_roots if args.scan_roots else DEFAULT_SCAN_ROOTS
    candidates = scan_candidates(args.github_root, scan_roots)

    summary = {
        "total_candidates": len(candidates),
        "new_file": sum(1 for c in candidates if c.action == "new_file"),
        "updated_file": sum(1 for c in candidates if c.action == "updated_file"),
        "identical_skip": sum(1 for c in candidates if c.action == "identical_skip"),
        "conflict_skip": sum(1 for c in candidates if c.action == "conflict_skip"),
    }
    print("ملخص المطابقة:", json.dumps(summary, ensure_ascii=False))

    if args.report_json:
        args.report_json.write_text(
            json.dumps({"summary": summary, "items": [asdict(c) for c in candidates]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    dry_run = not args.apply
    if not dry_run:
        ans = input("تأكيد نسخ الملفات الجديدة/المحدثة فقط؟ (y/n): ").strip().lower()
        if ans not in ("y", "yes", "نعم"):
            print("تم الإلغاء قبل التنفيذ.")
            return 0

    execute_transfer(candidates, dry_run=dry_run, stage_dir=args.stage_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

