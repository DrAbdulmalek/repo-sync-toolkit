
from dataclasses import dataclass, asdict
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys


IGNORED_DIRS: set[str] = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "venv",
    ".venv",
    "env",
    "node_modules",
    "dist",
    "build",
    ".cache",
}

# يطابق أسماء مثل: name(1).py أو name (2).zip أو name_copy.py
NUMBERED_SUFFIX_RE = re.compile(r"^(?P<stem>.+?)\s*\(\d+\)(?P<ext>\.[^.]+)$")


@dataclass
class DuplicateCandidate:
    source_path: str
    matched_against: str
    reason: str
    quarantine_target: str
    size_bytes: int


def sha256_file(path: Path) -> str | None:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


def index_repo_hashes(github_root: Path) -> dict[str, list[str]]:
    """يبني فهرساً لبصمات SHA-256 لجميع الملفات في المستودعات المستهدفة."""
    hash_to_repo_files: dict[str, list[str]] = {}
    if not github_root.exists() or not github_root.is_dir():
        return hash_to_repo_files

    for file_path in sorted(github_root.rglob("*")):
        if any(part in IGNORED_DIRS for part in file_path.parts):
            continue
        if not file_path.is_file() or file_path.is_symlink():
            continue
        digest = sha256_file(file_path)
        if digest:
            hash_to_repo_files.setdefault(digest, []).append(str(file_path))

    return hash_to_repo_files


def normalize_numbered_name(filename: str) -> str | None:
    match = NUMBERED_SUFFIX_RE.match(filename)
    if not match:
        return None
    return f"{match.group('stem').strip()}{match.group('ext')}"


def find_duplicate_downloads(
    downloads_dir: Path,
    github_root: Path,
    quarantine_dir: Path,
    include_subdirs: bool = False,
) -> list[DuplicateCandidate]:
    repo_hashes = index_repo_hashes(github_root)
    seen_download_hashes: dict[str, str] = {}
    candidates: list[DuplicateCandidate] = []

    iterator = downloads_dir.rglob("*") if include_subdirs else downloads_dir.iterdir()
    files = sorted(
        (p for p in iterator if p.is_file() and not p.is_symlink()),
        key=lambda p: p.name.lower(),
    )

    for item in files:
        if any(part in IGNORED_DIRS for part in item.parts):
            continue

        digest = sha256_file(item)
        if not digest:
            continue

        size_bytes = item.stat().st_size
        rel_name = item.relative_to(downloads_dir).as_posix()
        q_target = str(quarantine_dir / rel_name)

        # 1. تطابق بصمة الملف مع ملف موجود فعلاً داخل مستودعات GitHub
        if digest in repo_hashes:
            candidates.append(
                DuplicateCandidate(
                    source_path=str(item),
                    matched_against=repo_hashes[digest][0],
                    reason="identical_to_repo_file",
                    quarantine_target=q_target,
                    size_bytes=size_bytes,
                )
            )
            continue

        # 2. ملف مرقّم مثل file(1).ext وله نظير أصلي في ~/Downloads بنفس البصمة
        base_name = normalize_numbered_name(item.name)
        if base_name:
            base_peer = item.parent / base_name
            if base_peer.is_file() and sha256_file(base_peer) == digest:
                candidates.append(
                    DuplicateCandidate(
                        source_path=str(item),
                        matched_against=str(base_peer),
                        reason="numbered_duplicate_in_downloads",
                        quarantine_target=q_target,
                        size_bytes=size_bytes,
                    )
                )
                continue

        # 3. تكرار محتوى داخل ~/Downloads نفسه مع ملف تم فحصه مسبقاً
        if digest in seen_download_hashes:
            candidates.append(
                DuplicateCandidate(
                    source_path=str(item),
                    matched_against=seen_download_hashes[digest],
                    reason="duplicate_within_downloads",
                    quarantine_target=q_target,
                    size_bytes=size_bytes,
                )
            )
            continue

        seen_download_hashes[digest] = str(item)

    return candidates


def move_to_quarantine(candidates: list[DuplicateCandidate], apply: bool) -> dict[str, int]:
    moved = 0
    planned = 0
    total_bytes = 0

    for cand in candidates:
        src = Path(cand.source_path)
        dst = Path(cand.quarantine_target)
        total_bytes += cand.size_bytes

        if not apply:
            print(f"[Dry-Run] ({cand.reason}) {src} -> {dst}")
            planned += 1
            continue

        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        print(f"[Quarantined] ({cand.reason}) {src} -> {dst}")
        moved += 1

    return {
        "planned": planned,
        "moved": moved,
        "total_bytes": total_bytes,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="مقارنة ملفات ~/Downloads بمستودعات GitHub بالبصمة SHA-256 وعزل المكررات."
    )
    parser.add_argument(
        "--downloads-dir",
        type=Path,
        default=Path.home() / "Downloads",
        help="مسار مجلد التنزيلات (الافتراضي: ~/Downloads).",
    )
    parser.add_argument(
        "--github-root",
        type=Path,
        default=Path("/home/xorthomson/02_Projects/GitHub"),
        help="مسار مجلد مستودعات GitHub (الافتراضي: /home/xorthomson/02_Projects/GitHub).",
    )
    parser.add_argument(
        "--quarantine-dir",
        type=Path,
        default=Path("/tmp/downloads_quarantine"),
        help="مجلد العزل المؤقت (الافتراضي: /tmp/downloads_quarantine).",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="تضمين المجلدات الفرعية داخل ~/Downloads.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="تنفيذ النقل الفعلي إلى مجلد العزل (الافتراضي هو dry-run للمعاينة فقط).",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=None,
        help="حفظ تقرير المكررات بصيغة JSON.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    downloads_dir = args.downloads_dir.resolve()
    github_root = args.github_root.resolve()
    quarantine_dir = args.quarantine_dir.resolve()

    if not downloads_dir.exists() or not downloads_dir.is_dir():
        print(f"[خطأ] مجلد التنزيلات غير موجود: {downloads_dir}", file=sys.stderr)
        return 1

    if not github_root.exists() or not github_root.is_dir():
        print(f"[خطأ] مجلد مستودعات GitHub غير موجود: {github_root}", file=sys.stderr)
        return 1

    candidates = find_duplicate_downloads(
        downloads_dir=downloads_dir,
        github_root=github_root,
        quarantine_dir=quarantine_dir,
        include_subdirs=args.recursive,
    )

    print(f"عدد الملفات المكررة المكتشفة: {len(candidates)}")
    if args.report_json:
        args.report_json.write_text(
            json.dumps(
                {"count": len(candidates), "items": [asdict(c) for c in candidates]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    if not candidates:
        return 0

    if args.apply:
        confirm = input(
            f"تأكيد نقل {len(candidates)} ملفاً مكرراً إلى {quarantine_dir}؟ (y/n): "
        ).strip().lower()
        if confirm not in ("y", "yes", "نعم"):
            print("تم الإلغاء؛ لم يتم نقل أي ملف.")
            return 0

    stats = move_to_quarantine(candidates, apply=args.apply)
    print("ملخص التنفيذ:", json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

