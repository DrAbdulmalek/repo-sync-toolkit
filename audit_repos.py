
from dataclasses import dataclass, asdict
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


UNWANTED_DIRS: set[str] = {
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

UNWANTED_EXTENSIONS: set[str] = {
    ".zip",
    ".bundle",
    ".tar",
    ".tar.gz",
    ".tgz",
    ".tar.bz2",
    ".tar.xz",
    ".7z",
    ".rar",
    ".pyc",
    ".pyo",
    ".onnx",
    ".pt",
    ".pth",
    ".bin",
    ".safetensors",
}


@dataclass
class LargeFileFinding:
    path: str
    size_mb: float


@dataclass
class UnwantedFinding:
    path: str
    kind: str  # "dir" أو "file"
    reason: str


@dataclass
class RepoAuditReport:
    name: str
    path: str
    is_git_repo: bool
    current_branch: str
    unborn_head: bool
    dirty_count: int
    local_branches: list[str]
    remote_branches: list[str]
    large_files: list[LargeFileFinding]
    unwanted_items: list[UnwantedFinding]
    error: str | None = None


def run_git(repo_dir: Path, args: list[str], timeout: int = 30) -> tuple[int, str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_dir), *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", f"انتهت المهلة ({timeout}s) أثناء تنفيذ: git {' '.join(args)}"
    except OSError as exc:
        return 1, "", f"خطأ في تشغيل git: {exc}"


def has_unwanted_extension(path: Path) -> bool:
    name_low = path.name.lower()
    if path.suffix.lower() in UNWANTED_EXTENSIONS:
        return True
    return any(name_low.endswith(ext) for ext in UNWANTED_EXTENSIONS)


def scan_working_tree(repo_dir: Path, max_bytes: int) -> tuple[list[LargeFileFinding], list[UnwantedFinding]]:
    large_files: list[LargeFileFinding] = []
    unwanted_items: list[UnwantedFinding] = []
    seen_unwanted_dirs: set[Path] = set()

    for root, dirs, files in os.walk(repo_dir, topdown=True):
        root_path = Path(root)

        # تجاهل الدخول في .git وفحص المجلدات غير المرغوبة
        kept_dirs: list[str] = []
        for d in sorted(dirs, key=str.lower):
            if d == ".git":
                continue
            d_path = root_path / d
            if d in UNWANTED_DIRS:
                unwanted_items.append(
                    UnwantedFinding(path=str(d_path), kind="dir", reason=f"unwanted_dir:{d}")
                )
                seen_unwanted_dirs.add(d_path)
                continue
            kept_dirs.append(d)
        dirs[:] = kept_dirs

        for fname in sorted(files, key=str.lower):
            fpath = root_path / fname
            if fpath.is_symlink():
                continue

            if has_unwanted_extension(fpath):
                unwanted_items.append(
                    UnwantedFinding(
                        path=str(fpath),
                        kind="file",
                        reason=f"unwanted_ext:{fpath.suffix.lower() or fname}",
                    )
                )

            try:
                size = fpath.stat().st_size
            except OSError:
                continue

            if size >= max_bytes:
                large_files.append(
                    LargeFileFinding(
                        path=str(fpath),
                        size_mb=round(size / (1024 * 1024), 2),
                    )
                )

    large_files.sort(key=lambda item: item.size_mb, reverse=True)
    return large_files, unwanted_items


def audit_single_repo(repo_dir: Path, max_bytes: int) -> RepoAuditReport:
    name = repo_dir.name
    if not (repo_dir / ".git").exists():
        large_files, unwanted_items = scan_working_tree(repo_dir, max_bytes)
        return RepoAuditReport(
            name=name,
            path=str(repo_dir),
            is_git_repo=False,
            current_branch="-",
            unborn_head=False,
            dirty_count=0,
            local_branches=[],
            remote_branches=[],
            large_files=large_files,
            unwanted_items=unwanted_items,
            error="ليس مستودع Git مهيأ (.git غير موجود)",
        )

    unborn = False
    branch = "?"
    brc, bout, berr = run_git(repo_dir, ["symbolic-ref", "--short", "HEAD"])
    if brc == 0 and bout:
        branch = bout
    else:
        # تحقق إن كان HEAD غير مولود بعد (مستودع بلا التزامات)
        vrc, _, _ = run_git(repo_dir, ["rev-parse", "--verify", "HEAD"])
        if vrc != 0:
            unborn = True
            branch = "(unborn)"
        else:
            branch = berr or "?"

    src, sout, serr = run_git(repo_dir, ["status", "--porcelain"])
    dirty_count = len([line for line in sout.splitlines() if line.strip()]) if src == 0 else 0

    lrc, lout, _ = run_git(repo_dir, ["for-each-ref", "--format=%(refname:short)", "refs/heads"])
    local_branches = [line.strip() for line in lout.splitlines() if line.strip()] if lrc == 0 else []

    rrc, rout, _ = run_git(repo_dir, ["for-each-ref", "--format=%(refname:short)", "refs/remotes"])
    remote_branches = [line.strip() for line in rout.splitlines() if line.strip()] if rrc == 0 else []

    large_files, unwanted_items = scan_working_tree(repo_dir, max_bytes)

    return RepoAuditReport(
        name=name,
        path=str(repo_dir),
        is_git_repo=True,
        current_branch=branch,
        unborn_head=unborn,
        dirty_count=dirty_count,
        local_branches=local_branches,
        remote_branches=remote_branches,
        large_files=large_files,
        unwanted_items=unwanted_items,
        error=serr if src != 0 else None,
    )


def print_report(reports: list[RepoAuditReport], max_mb: float) -> None:
    print(f"\n=== تقرير تدقيق المستودعات (حد الملفات الكبيرة >= {max_mb} MB) ===")
    for idx, rep in enumerate(reports, start=1):
        print(f"\n{idx}. [{rep.name}] ({rep.path})")
        if not rep.is_git_repo:
            print(f"   - الحالة: غير مهيأ بـ Git | ملفات كبيرة: {len(rep.large_files)} | غير مرغوب: {len(rep.unwanted_items)}")
            continue

        print(
            f"   - الفرع الحالي: {rep.current_branch}"
            f"{' [بلا التزامات بعد]' if rep.unborn_head else ''}"
            f" | تعديلات غير ملتزم بها (dirty): {rep.dirty_count}"
        )
        print(
            f"   - الفروع المحلية ({len(rep.local_branches)}): {', '.join(rep.local_branches) or 'لا يوجد'}"
            f" | الفروع البعيدة ({len(rep.remote_branches)}): {', '.join(rep.remote_branches) or 'لا يوجد'}"
        )
        if rep.error:
            print(f"   - تنبيه Git: {rep.error}")

        if rep.large_files:
            print(f"   - ملفات كبيرة ({len(rep.large_files)}):")
            for lf in rep.large_files[:10]:
                print(f"       * {lf.size_mb} MB -> {lf.path}")

        if rep.unwanted_items:
            print(f"   - عناصر غير مرغوبة ({len(rep.unwanted_items)}):")
            for uw in rep.unwanted_items[:15]:
                print(f"       * [{uw.kind}] ({uw.reason}) -> {uw.path}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="تدقيق حالة Git والفروع والملفات الكبيرة أو غير المرغوبة في مجلد المستودعات."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path("/home/xorthomson/02_Projects/GitHub"),
        help="مسار مجلد المستودعات (الافتراضي: /home/xorthomson/02_Projects/GitHub).",
    )
    parser.add_argument(
        "--max-mb",
        type=float,
        default=25.0,
        help="الحد الأدنى لحجم الملف بالميجابايت لاعتباره كبيراً (الافتراضي: 25 MB).",
    )
    parser.add_argument(
        "--report-json",
        type=Path,
        default=None,
        help="حفظ تقرير التدقيق الكامل بصيغة JSON.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root_dir = args.root.resolve()
    if not root_dir.exists() or not root_dir.is_dir():
        print(f"[خطأ] المسار غير موجود: {root_dir}", file=sys.stderr)
        return 1

    if args.max_mb <= 0:
        print("[خطأ] قيمة --max-mb يجب أن تكون أكبر من الصفر.", file=sys.stderr)
        return 1

    max_bytes = int(args.max_mb * 1024 * 1024)
    entries = sorted(
        (p for p in root_dir.iterdir() if p.is_dir() and not p.name.startswith(".")),
        key=lambda p: p.name.lower(),
    )

    if not entries:
        print(f"لا توجد مجلدات مشاريع داخل: {root_dir}")
        return 0

    reports = [audit_single_repo(entry, max_bytes=max_bytes) for entry in entries]
    print_report(reports, max_mb=args.max_mb)

    if args.report_json:
        args.report_json.write_text(
            json.dumps([asdict(r) for r in reports], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\nتم حفظ تقرير JSON في: {args.report_json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

