from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys


DEFAULT_SKIP_DIRS: set[str] = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "node_modules",
}


@dataclass
class FileRecord:
    path: str
    rel_path: str
    size_bytes: int
    mtime: float
    sha256: str


@dataclass
class MovedDuplicate:
    sha256: str
    kept_path: str
    source_path: str
    quarantine_path: str
    size_bytes: int


@dataclass
class QuarantineReport:
    generated_at: str
    roots: list[str]
    quarantine_dir: str
    dry_run: bool
    keep_policy: str
    scanned_files: int
    unique_hashes: int
    duplicate_groups: int
    moved_count: int
    reclaimed_bytes: int
    reclaimed_mb: float
    errors: list[str]
    moved_items: list[MovedDuplicate]


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def collect_files(roots: list[Path], skip_dirs: set[str], errors: list[str]) -> list[FileRecord]:
    records: list[FileRecord] = []

    for root in roots:
        resolved_root = root.resolve()
        if not resolved_root.exists() or not resolved_root.is_dir():
            errors.append(f"المسار غير موجود أو ليس مجلداً: {resolved_root}")
            continue

        for dirpath, dirnames, filenames in os.walk(resolved_root, topdown=True, followlinks=False):
            dirnames[:] = sorted(
                (d for d in dirnames if d not in skip_dirs and not d.startswith(".tmp")),
                key=str.lower,
            )
            current_dir = Path(dirpath)

            for fname in sorted(filenames, key=str.lower):
                fpath = current_dir / fname
                if fpath.is_symlink():
                    continue
                try:
                    stat = fpath.stat()
                    if not fpath.is_file():
                        continue
                    digest = compute_sha256(fpath)
                    try:
                        rel = str(fpath.relative_to(resolved_root))
                    except ValueError:
                        rel = fpath.name

                    records.append(
                        FileRecord(
                            path=str(fpath),
                            rel_path=rel,
                            size_bytes=stat.st_size,
                            mtime=stat.st_mtime,
                            sha256=digest,
                        )
                    )
                except OSError as exc:
                    errors.append(f"تعذر قراءة أو حساب بصمة {fpath}: {exc}")

    return records


def choose_keeper(group: list[FileRecord], policy: str) -> tuple[FileRecord, list[FileRecord]]:
    if policy == "oldest":
        ordered = sorted(group, key=lambda r: (r.mtime, r.path.lower()))
    elif policy == "newest":
        ordered = sorted(group, key=lambda r: (-r.mtime, r.path.lower()))
    else:  # "first"
        ordered = sorted(group, key=lambda r: r.path.lower())
    return ordered[0], ordered[1:]


def unique_quarantine_destination(quarantine_root: Path, rec: FileRecord) -> Path:
    safe_rel = Path(rec.rel_path.lstrip("/"))
    candidate = quarantine_root / safe_rel
    if not candidate.exists():
        return candidate

    short_hash = rec.sha256[:8]
    stem = candidate.stem
    suffix = candidate.suffix
    return candidate.with_name(f"{stem}_{short_hash}{suffix}")


def run_dedup_quarantine(
    roots: list[Path],
    quarantine_dir: Path,
    report_path: Path,
    keep_policy: str = "first",
    dry_run: bool = True,
    extra_skip_dirs: set[str] | None = None,
) -> QuarantineReport:
    skip_dirs = set(DEFAULT_SKIP_DIRS)
    if extra_skip_dirs:
        skip_dirs.update(extra_skip_dirs)

    errors: list[str] = []
    records = collect_files(roots, skip_dirs=skip_dirs, errors=errors)

    by_hash: dict[str, list[FileRecord]] = {}
    for rec in records:
        by_hash.setdefault(rec.sha256, []).append(rec)

    dup_groups = {h: items for h, items in by_hash.items() if len(items) > 1}
    moved_items: list[MovedDuplicate] = []
    reclaimed_bytes = 0

    if not dry_run and dup_groups:
        quarantine_dir.mkdir(parents=True, exist_ok=True)

    for digest, group in sorted(dup_groups.items(), key=lambda kv: kv[0]):
        keeper, duplicates = choose_keeper(group, policy=keep_policy)
        for dup in duplicates:
            src_path = Path(dup.path)
            dest_path = unique_quarantine_destination(quarantine_dir, dup)

            if dry_run:
                print(f"[Dry-Run] إبقاء: {keeper.path} | نقل مكرر: {src_path} -> {dest_path}")
            else:
                try:
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(src_path), str(dest_path))
                    print(f"[Quarantined] {src_path} -> {dest_path}")
                except OSError as exc:
                    errors.append(f"فشل نقل {src_path} إلى {dest_path}: {exc}")
                    continue

            moved_items.append(
                MovedDuplicate(
                    sha256=digest,
                    kept_path=keeper.path,
                    source_path=dup.path,
                    quarantine_path=str(dest_path),
                    size_bytes=dup.size_bytes,
                )
            )
            reclaimed_bytes += dup.size_bytes

    report = QuarantineReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        roots=[str(r.resolve()) for r in roots],
        quarantine_dir=str(quarantine_dir.resolve()),
        dry_run=dry_run,
        keep_policy=keep_policy,
        scanned_files=len(records),
        unique_hashes=len(by_hash),
        duplicate_groups=len(dup_groups),
        moved_count=len(moved_items),
        reclaimed_bytes=reclaimed_bytes,
        reclaimed_mb=round(reclaimed_bytes / (1024 * 1024), 2),
        errors=errors,
        moved_items=moved_items,
    )

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(asdict(report), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="فحص الملفات المتكررة بالبصمة الرقمية SHA-256 ونقل المكررات إلى مجلد عزل مع تقرير JSON."
    )
    parser.add_argument(
        "--roots",
        nargs="+",
        type=Path,
        required=True,
        help="مسار أو أكثر لفحص التكرارات داخله.",
    )
    parser.add_argument(
        "--quarantine-dir",
        type=Path,
        default=Path("/tmp/dedup_quarantine"),
        help="مجلد العزل لنقل النسخ المكررة إليه (الافتراضي: /tmp/dedup_quarantine).",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=Path("/tmp/dedup_quarantine_report.json"),
        help="مسار حفظ تقرير JSON (الافتراضي: /tmp/dedup_quarantine_report.json).",
    )
    parser.add_argument(
        "--keep",
        choices=["first", "oldest", "newest"],
        default="first",
        help="قاعدة اختيار النسخة المرجعية التي تُبقى (first / oldest / newest).",
    )
    parser.add_argument(
        "--skip-dirs",
        nargs="*",
        default=[],
        help="أسماء مجلدات إضافية لتجاهلها أثناء الفحص.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="تنفيذ النقل الفعلي إلى مجلد العزل؛ بدونها يعمل السكربت كمعاينة (--dry-run).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = run_dedup_quarantine(
        roots=args.roots,
        quarantine_dir=args.quarantine_dir,
        report_path=args.report_json,
        keep_policy=args.keep,
        dry_run=not args.apply,
        extra_skip_dirs=set(args.skip_dirs),
    )

    print("\n=== ملخص فحص وعزل التكرارات (SHA-256) ===")
    print(f"الوضع           : {'معاينة (--dry-run)' if report.dry_run else 'تنفيذ فعلي (--apply)'}")
    print(f"إجمالي الملفات : {report.scanned_files}")
    print(f"بصمات فريدة     : {report.unique_hashes}")
    print(f"مجموعات مكررة  : {report.duplicate_groups}")
    print(f"الملفات المنقولة: {report.moved_count} ({report.reclaimed_mb} MB)")
    print(f"تقرير JSON      : {args.report_json.resolve()}")
    if report.errors:
        print(f"تنبيهات/أخطاء  : {len(report.errors)}")
        for err in report.errors[:10]:
            print(f"  - {err}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
