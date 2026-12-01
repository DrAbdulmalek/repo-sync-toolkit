import argparse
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
    behind_remote: int   # تغييرات في GitHub غير موجودة محلياً (يلزمها pull)
    ahead_remote: int    # تغييرات محلية غير مرفوعة إلى GitHub (يلزمها push)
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
        return 124, "", f"انتهت المهلة ({timeout}s) أثناء تنفيذ: git {' '.join(args)}"
    except OSError as exc:
        return 1, "", f"خطأ في تشغيل git: {exc}"


def inspect_repo(repo_dir: Path, timeout: int = 180) -> RepoDelta:
    name = repo_dir.name
    rc, branch, err = run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"], timeout=min(timeout, 30))
    if rc != 0 or not branch:
        return RepoDelta(name, repo_dir, "?", 0, 0, 0, error=err or "تعذر قراءة الفرع الحالي")

    # جلب التحديثات من origin لفحص الفروقات بدقة دون إيقاف بقية المستودعات عند انتهاء المهلة
    frc, _, ferr = run_git(repo_dir, ["fetch", "--prune", "origin"], timeout=timeout)
    if frc != 0:
        return RepoDelta(name, repo_dir, branch, 0, 0, 0, error=f"فشل fetch: {ferr}")

    # فحص التعديلات المحلية غير الملتزم بها
    src, status_out, serr = run_git(repo_dir, ["status", "--porcelain"], timeout=min(timeout, 30))
    if src != 0:
        return RepoDelta(name, repo_dir, branch, 0, 0, 0, error=f"فشل status: {serr}")
    dirty_count = len([line for line in status_out.splitlines() if line.strip()])

    # مقارنة الفرع المحلي مع origin/<branch>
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
    print("\n=== ملخص التغييرات المكتشفة قبل المزامنة ===")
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
    print("=============================================\n")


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
        print(f"[Dry-Run] [{delta.name}] سيتم تنفيذ: git -C {delta.path} {' '.join(cmd)}")
        return

    rc, out, err = run_git(delta.path, cmd, timeout=timeout)
    if rc == 0:
        print(f"نجح [{delta.name}] ({direction}): {out or 'تم التحديث.'}")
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
    parser.add_argument(
        "--root",
        type=Path,
        required=True,
        help="المجلد الذي يحتوي مجلدات المستودعات المحلية.",
    )
    parser.add_argument(
        "--only-repos",
        nargs="+",
        default=None,
        help="تقييد الفحص والمزامنة بأسماء مستودعات محددة فقط.",
    )
    parser.add_argument(
        "--repos-file",
        type=Path,
        default=None,
        help="مسار ملف نصي يحتوي أسماء المستودعات (اسم واحد في كل سطر؛ يُتجاهل الفارغ و#).",
    )
    parser.add_argument(
        "--direction",
        choices=["ask", "pull", "push"],
        default="ask",
        help="اتجاه المزامنة: ask (اختيار تفاعلي لكل مستودع)، pull (من GitHub)، أو push (إلى GitHub).",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=180,
        help="مهلة تنفيذ أوامر Git الشبكية بالثواني (الافتراضي: 180).",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="تأكيد التنفيذ تلقائياً دون سؤال في الطرفية.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="عرض الأوامر التي ستُنفذ فقط دون تعديل أي مستودع.",
    )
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
        "pull": "pull",
        "push": "push",
        "skip": "skip",
    }

    prompt_map = {
        "pull": "1 (pull)",
        "push": "2 (push)",
        "skip": "3 (skip)",
    }

    # اختيار الاتجاه لكل مستودع بعد فصل الحالة عن أرقام الخيارات
    chosen_directions: dict[str, str] = {}
    for d in deltas:
        if d.error:
            print(f"\n[{d.name}] -> تخطي تلقائي (خطأ: {d.error})")
            chosen_directions[d.name] = "skip"
            continue

        if d.behind_remote == 0 and d.ahead_remote == 0:
            print(
                f"\n[{d.name}] ({d.branch}) -> متطابق مع origin "
                f"(0 behind / 0 ahead) | dirty={d.dirty_files} -> تخطي تلقائي"
            )
            chosen_directions[d.name] = "skip"
            continue

        if args.direction in ("pull", "push"):
            chosen_directions[d.name] = args.direction
            continue

        default_action = "skip"
        if d.behind_remote > 0 and d.dirty_files == 0:
            default_action = "pull"
        elif d.ahead_remote > 0:
            default_action = "push"

        print("\n--------------------------------------------------")
        print(f"المستودع : {d.name}  (الفرع: {d.branch})")
        print(f"الحالة   : behind={d.behind_remote} | ahead={d.ahead_remote} | dirty={d.dirty_files}")
        if d.dirty_files > 0 and d.behind_remote > 0:
            print("ملاحظة  : يوجد تعديلات محلية (dirty)؛ يُفضّل تخزينها أو تخطي pull.")

        while True:
            ans = input(
                f"الخيارات: [1] pull  |  [2] push  |  [3] skip  (Enter = {prompt_map[default_action]}): "
            ).strip().lower()
            if ans == "":
                chosen_directions[d.name] = default_action
                break
            if ans in choice_map:
                chosen_directions[d.name] = choice_map[ans]
                break
            print("أدخل 1 أو 2 أو 3 أو اضغط Enter فقط.")

    active_actions = [(d, chosen_directions[d.name]) for d in deltas if chosen_directions[d.name] != "skip"]
    if not active_actions:
        print("لا توجد عمليات مزامنة مختارة. تم الإنهاء.")
        return 0

    print("\nسيتم تنفيذ العمليات التالية:")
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
