
import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import subprocess
import sys


AUDIT_SCRIPT_CONTENT = '''from dataclasses import dataclass, asdict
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
    kind: str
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

    for root, dirs, files in os.walk(repo_dir, topdown=True):
        root_path = Path(root)

        kept_dirs: list[str] = []
        for d in sorted(dirs, key=str.lower):
            if d == ".git":
                continue
            d_path = root_path / d
            if d in UNWANTED_DIRS:
                unwanted_items.append(
                    UnwantedFinding(path=str(d_path), kind="dir", reason=f"unwanted_dir:{d}")
                )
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
    print(f"\\n=== تقرير تدقيق المستودعات (حد الملفات الكبيرة >= {max_mb} MB) ===")
    for idx, rep in enumerate(reports, start=1):
        print(f"\\n{idx}. [{rep.name}] ({rep.path})")
        if not rep.is_git_repo:
            print(f"   - الحالة: غير مهيأ بـ Git | ملفات كبيرة: {len(rep.large_files)} | غير مرغوب: {len(rep.unwanted_items)}")
            continue

        print(
            f"   - الفرع الحالي: {rep.current_branch}"
            f"{\\' [بلا التزامات بعد]\\' if rep.unborn_head else \\'\\'}"
            f" | تعديلات غير ملتزم بها (dirty): {rep.dirty_count}"
        )
        print(
            f"   - الفروع المحلية ({len(rep.local_branches)}): {\\', \\'.join(rep.local_branches) or \\'لا يوجد\\'}"
            f" | الفروع البعيدة ({len(rep.remote_branches)}): {\\', \\'.join(rep.remote_branches) or \\'لا يوجد\\'}"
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
        help="مسار مجلد المستودعات.",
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
        print(f"\\nتم حفظ تقرير JSON في: {args.report_json}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''

SYNC_SCRIPT_CONTENT = '''import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys


@dataclass
class RepoDelta:
    name: str
    path: Path
    branch: str
    dirty_files: int
    behind_remote: int
    ahead_remote: int
    error: str | None = None


def run_git(repo_dir: Path, args: list[str], timeout: int = 180) -> tuple[int, str, str]:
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
        return 124, "", f"انتهت المهلة ({timeout}s) أثناء تنفيذ: git {\\' \\'.join(args)}"
    except OSError as exc:
        return 1, "", f"خطأ في تشغيل git: {exc}"


def inspect_repo(repo_dir: Path, timeout: int = 180) -> RepoDelta:
    name = repo_dir.name
    rc, branch, err = run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"], timeout=min(timeout, 30))
    if rc != 0 or not branch:
        return RepoDelta(name, repo_dir, "?", 0, 0, 0, error=err or "تعذر قراءة الفرع الحالي")

    frc, _, ferr = run_git(repo_dir, ["fetch", "--prune", "origin"], timeout=timeout)
    if frc != 0:
        return RepoDelta(name, repo_dir, branch, 0, 0, 0, error=f"فشل fetch: {ferr}")

    src, status_out, serr = run_git(repo_dir, ["status", "--porcelain"], timeout=min(timeout, 30))
    if src != 0:
        return RepoDelta(name, repo_dir, branch, 0, 0, 0, error=f"فشل status: {serr}")
    dirty_count = len([line for line in status_out.splitlines() if line.strip()])

    upstream = f"origin/{branch}"
    urc, counts_out, _ = run_git(
        repo_dir,
        ["rev-list", "--left-right", "--count", f"{upstream}...HEAD"],
        timeout=min(timeout, 30),
    )
    behind, ahead = 0, 0
    if urc == 0 and counts_out:
        parts = counts_out.split()
        if len(parts) == 2:
            behind = int(parts[0])
            ahead = int(parts[1])

    return RepoDelta(
        name=name,
        path=repo_dir,
        branch=branch,
        dirty_files=dirty_count,
        behind_remote=behind,
        ahead_remote=ahead,
    )


def print_delta_summary(deltas: list[RepoDelta]) -> None:
    print("\\n=== ملخص التغييرات المكتشفة قبل المزامنة ===")
    for idx, d in enumerate(deltas, start=1):
        if d.error:
            print(f"{idx}. [{d.name}] ({d.branch}) -> خطأ: {d.error}")
            continue
        print(
            f"{idx}. [{d.name}] فرع: {d.branch} | "
            f"من GitHub إليك (behind/pull): {d.behind_remote} التزام | "
            f"من جهازك إلى GitHub (ahead/push): {d.ahead_remote} التزام | "
            f"تعديلات محلية غير ملتزم بها (dirty): {d.dirty_files}"
        )
    print("=============================================\\n")


def sync_single_repo(delta: RepoDelta, direction: str, dry_run: bool, timeout: int = 180) -> None:
    if delta.error:
        print(f"تخطي [{delta.name}] بسبب خطأ سابق: {delta.error}")
        return
    if direction == "skip":
        print(f"تخطي [{delta.name}].")
        return

    if direction == "pull":
        if delta.dirty_files > 0:
            print(f"تنبيه [{delta.name}]: يوجد {delta.dirty_files} تعديل محلي غير ملتزم به؛ أُلغي pull للأمان.")
            return
        cmd = ["pull", "--ff-only", "origin", delta.branch]
    elif direction == "push":
        cmd = ["push", "origin", delta.branch]
    else:
        print(f"اتجاه غير معروف ({direction}) لـ [{delta.name}]؛ تم التخطي.")
        return

    if dry_run:
        print(f"[Dry-Run] [{delta.name}] سيتم تنفيذ: git -C {delta.path} {\\' \\'.join(cmd)}")
        return

    rc, out, err = run_git(delta.path, cmd, timeout=timeout)
    if rc == 0:
        print(f"نجح [{delta.name}] ({direction}): {out or \\'تم التحديث.\\'}")
    else:
        print(f"فشل [{delta.name}] ({direction}): {err or out}")


def load_repos_from_file(repos_file: Path) -> list[str]:
    names: list[str] = []
    for raw_line in repos_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        names.append(line)
    return names


def discover_git_repos(root_dir: Path, only_repos: list[str] | None = None) -> list[Path]:
    allowed = {name.lower() for name in only_repos} if only_repos else None
    repos: list[Path] = []
    for child in sorted(root_dir.iterdir(), key=lambda p: p.name.lower()):
        if child.is_dir() and (child / ".git").exists():
            if allowed is not None and child.name.lower() not in allowed:
                continue
            repos.append(child)
    return repos


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="مزامنة مستودعات Git محلية بالاتجاهين بعد عرض الفروقات وأخذ التأكيد."
    )
    parser.add_argument("--root", type=Path, required=True, help="المجلد الذي يحتوي مجلدات المستودعات المحلية.")
    parser.add_argument("--only-repos", nargs="+", default=None, help="تقييد الفحص والمزامنة بأسماء مستودعات محددة فقط.")
    parser.add_argument("--repos-file", type=Path, default=None, help="مسار ملف نصي يحتوي أسماء المستودعات.")
    parser.add_argument("--direction", choices=["ask", "pull", "push"], default="ask", help="اتجاه المزامنة.")
    parser.add_argument("--timeout", type=int, default=180, help="مهلة تنفيذ أوامر Git الشبكية بالثواني.")
    parser.add_argument("--yes", action="store_true", help="تأكيد التنفيذ تلقائياً دون سؤال في الطرفية.")
    parser.add_argument("--dry-run", action="store_true", help="عرض الأوامر التي ستُنفذ فقط دون تعديل أي مستودع.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root_dir = args.root.resolve()
    if not root_dir.exists() or not root_dir.is_dir():
        print(f"المجلد غير موجود: {root_dir}", file=sys.stderr)
        return 1

    if args.timeout <= 0:
        print("قيمة --timeout يجب أن تكون أكبر من الصفر.", file=sys.stderr)
        return 1

    selected_repos: list[str] = list(args.only_repos) if args.only_repos else []
    if args.repos_file:
        resolved_file = args.repos_file.resolve()
        if not resolved_file.exists() or not resolved_file.is_file():
            print(f"ملف المستودعات غير موجود: {resolved_file}", file=sys.stderr)
            return 1
        selected_repos.extend(load_repos_from_file(resolved_file))

    repos = discover_git_repos(root_dir, only_repos=selected_repos or None)
    if not repos:
        print(f"لم يتم العثور على مستودعات Git مطابقة داخل: {root_dir}")
        return 0

    deltas = [inspect_repo(r, timeout=args.timeout) for r in repos]
    print_delta_summary(deltas)

    choice_map = {
        "1": "pull",
        "2": "push",
        "3": "skip",
        "": "skip",
        "pull": "pull",
        "push": "push",
        "skip": "skip",
    }

    chosen_directions: dict[str, str] = {}
    for d in deltas:
        if d.error:
            chosen_directions[d.name] = "skip"
            continue
        if args.direction in ("pull", "push"):
            chosen_directions[d.name] = args.direction
            continue

        while True:
            ans = input(
                f"اختر اتجاه المزامنة لـ [{d.name}] "
                f"(1 = pull تنزيل {d.behind_remote} / 2 = push رفع {d.ahead_remote} / 3 أو Enter = skip تخطي): "
            ).strip().lower()
            if ans in choice_map:
                chosen_directions[d.name] = choice_map[ans]
                break
            print("الرجاء إدخال 1 (pull) أو 2 (push) أو 3 / Enter (skip)")

    active_actions = [(d, chosen_directions[d.name]) for d in deltas if chosen_directions[d.name] != "skip"]
    if not active_actions:
        print("لا توجد عمليات مزامنة مختارة. تم الإنهاء.")
        return 0

    print("\\nسيتم تنفيذ العمليات التالية:")
    for d, dir_choice in active_actions:
        print(f"  - {d.name}: {dir_choice} (behind={d.behind_remote}, ahead={d.ahead_remote}, dirty={d.dirty_files})")

    if not args.yes and not args.dry_run:
        confirm = input("هل تؤكد البدء بالمزامنة الآن؟ (y/n): ").strip().lower()
        if confirm not in ("y", "yes", "نعم"):
            print("تم إلغاء العملية قبل التنفيذ.")
            return 0

    for d, dir_choice in active_actions:
        sync_single_repo(d, dir_choice, dry_run=args.dry_run, timeout=args.timeout)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


@dataclass
class AppConfig:
    root_dir: Path
    audit_script: Path
    sync_script: Path
    report_json: Path
    clean_repos_file: Path
    max_mb: float = 25.0
    timeout: int = 180


def generate_scripts(cfg: AppConfig) -> None:
    cfg.root_dir.mkdir(parents=True, exist_ok=True)
    cfg.audit_script.write_text(AUDIT_SCRIPT_CONTENT.lstrip(), encoding="utf-8")
    cfg.sync_script.write_text(SYNC_SCRIPT_CONTENT.lstrip(), encoding="utf-8")
    print(f"تم توليد/تحديث: {cfg.audit_script}")
    print(f"تم توليد/تحديث: {cfg.sync_script}")


def run_audit(cfg: AppConfig) -> int:
    if not cfg.audit_script.exists():
        generate_scripts(cfg)
    cmd = [
        sys.executable,
        str(cfg.audit_script),
        "--root",
        str(cfg.root_dir),
        "--max-mb",
        str(cfg.max_mb),
        "--report-json",
        str(cfg.report_json),
    ]
    return subprocess.run(cmd, check=False).returncode


def save_clean_repos(cfg: AppConfig) -> list[str]:
    if not cfg.report_json.exists():
        print("ملف التقرير غير موجود؛ جارٍ تشغيل التدقيق أولاً...")
        rc = run_audit(cfg)
        if rc != 0 or not cfg.report_json.exists():
            return []

    data = json.loads(cfg.report_json.read_text(encoding="utf-8"))
    clean = [
        r["name"]
        for r in data
        if r.get("is_git_repo")
        and not r.get("unborn_head")
        and not r.get("error")
        and r.get("dirty_count", 0) == 0
        and not r.get("large_files")
        and not r.get("unwanted_items")
    ]
    cfg.clean_repos_file.write_text("\n".join(clean) + ("\n" if clean else ""), encoding="utf-8")
    print(f"تم حفظ {len(clean)} مستودع نظيف في: {cfg.clean_repos_file}")
    if clean:
        print("المستودعات النظيفة:", ", ".join(clean))
    else:
        print("لا توجد مستودعات نظيفة حالياً.")
    return clean


def run_sync(cfg: AppConfig, dry_run: bool, auto_yes: bool = False, direction: str = "ask") -> int:
    if not cfg.sync_script.exists():
        generate_scripts(cfg)

    clean = save_clean_repos(cfg)
    if not clean or not cfg.clean_repos_file.exists() or cfg.clean_repos_file.stat().st_size == 0:
        print("تم إيقاف المزامنة لعدم وجود مستودعات نظيفة في القائمة.")
        return 0

    cmd = [
        sys.executable,
        str(cfg.sync_script),
        "--root",
        str(cfg.root_dir),
        "--repos-file",
        str(cfg.clean_repos_file),
        "--timeout",
        str(cfg.timeout),
        "--direction",
        direction,
    ]
    if dry_run:
        cmd.append("--dry-run")
    if auto_yes and not dry_run:
        cmd.append("--yes")

    return subprocess.run(cmd, check=False).returncode


def print_menu(cfg: AppConfig) -> None:
    print("\n========================================================")
    print("   مركز التحكم بالمستودعات (Repo Control Center)")
    print("========================================================")
    print(f"المجلد الجذري : {cfg.root_dir}")
    print(f"حد الملفات    : {cfg.max_mb} MB | المهلة: {cfg.timeout}s")
    print(f"تقرير JSON    : {cfg.report_json}")
    print(f"قائمة النظيفة : {cfg.clean_repos_file}")
    print("--------------------------------------------------------")
    print("1) توليد/تحديث سكربتي audit_repos.py و repo_sync.py")
    print("2) تشغيل تدقيق المستودعات وحفظ التقرير JSON")
    print("3) استخراج وحفظ قائمة المستودعات النظيفة في ملف")
    print("4) معاينة مزامنة المستودعات النظيفة (--dry-run)")
    print("5) تنفيذ مزامنة المستودعات النظيفة فعلياً")
    print("6) تشغيل دورة كاملة: توليد -> تدقيق -> حفظ النظيفة -> معاينة")
    print("0) خروج")
    print("========================================================")


def interactive_loop(cfg: AppConfig) -> int:
    while True:
        print_menu(cfg)
        choice = input("اختر رقماً: ").strip()
        if choice == "0":
            print("تم الخروج.")
            return 0
        if choice == "1":
            generate_scripts(cfg)
        elif choice == "2":
            run_audit(cfg)
        elif choice == "3":
            save_clean_repos(cfg)
        elif choice == "4":
            run_sync(cfg, dry_run=True)
        elif choice == "5":
            run_sync(cfg, dry_run=False)
        elif choice == "6":
            generate_scripts(cfg)
            if run_audit(cfg) == 0:
                run_sync(cfg, dry_run=True)
        else:
            print("خيار غير صالح؛ أدخل رقماً من القائمة.")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="تطبيق تفاعلي لتوليد وتدقيق ومزامنة المستودعات.")
    parser.add_argument("--root", type=Path, default=Path("/home/xorthomson/02_Projects/GitHub"))
    parser.add_argument("--max-mb", type=float, default=25.0)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--report-json", type=Path, default=Path("/tmp/repos_audit.json"))
    parser.add_argument("--clean-repos-file", type=Path, default=Path("/tmp/clean_repos.txt"))
    parser.add_argument(
        "--action",
        choices=["menu", "generate", "audit", "extract-clean", "dry-run-sync", "sync"],
        default="menu",
        help="تشغيل إجراء محدد مباشرة دون قائمة تفاعلية.",
    )
    parser.add_argument("--yes", action="store_true", help="تأكيد المزامنة دون سؤال إضافي.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    root_dir = args.root.resolve()
    cfg = AppConfig(
        root_dir=root_dir,
        audit_script=root_dir / "audit_repos.py",
        sync_script=root_dir / "repo_sync.py",
        report_json=args.report_json.resolve(),
        clean_repos_file=args.clean_repos_file.resolve(),
        max_mb=args.max_mb,
        timeout=args.timeout,
    )

    if args.action == "menu":
        return interactive_loop(cfg)
    if args.action == "generate":
        generate_scripts(cfg)
        return 0
    if args.action == "audit":
        return run_audit(cfg)
    if args.action == "extract-clean":
        save_clean_repos(cfg)
        return 0
    if args.action == "dry-run-sync":
        return run_sync(cfg, dry_run=True)
    if args.action == "sync":
        return run_sync(cfg, dry_run=False, auto_yes=args.yes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

