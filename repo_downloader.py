#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""منزّل المستودعات — repo_downloader.py
يجلب كل مستودعات حسابك على GitHub عبر API، يقارنها بمجلد المستودعات المحلي،
ويستنسخ الجديد فقط — الموجود محليًا يُتخطى فورًا ولا يُعاد تنزيله أبدًا.

واجهتان:
  • رسومية (tkinter) تُفتح من قائمة ابدأ عبر repo_downloader_launcher.sh
  • طرفية مرقّمة بنفس أسلوب repo_sync.py (1 = الكل، 2 = اختيار بالأرقام…)

بلا تبعيات خارجية: urllib + subprocess + tkinter اختياري.
التوكن (اختياري لكنه يفعّل المستودعات الخاصة) يُقرأ من:
  GITHUB_TOKEN ثم `gh auth token` ثم مطالبة إدخال (CLI فقط).
لا يُكتب التوكن في أي ملف أو سجل.

الاستخدام:
  python3 repo_downloader.py            # واجهة رسومية إن أمكن وإلا الطرفية
  python3 repo_downloader.py --cli      # الطرفية إجباريًا
  python3 repo_downloader.py --list-only --dry-run   # فحص وعرض الجديد فقط
  python3 repo_downloader.py --all      # تحميل كل الجديد دون تفاعل
  python3 repo_downloader.py --select 1,3-5
خيارات: --root PATH  --owner NAME  --shallow  --skip-archived  --skip-forks
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ── ثوابت البيئة (قيم جهازك الافتراضية) ────────────────────────────────
DEFAULT_OWNER = "DrAbdulmalek"
DEFAULT_ROOT = "/home/xorthomson/02_Projects/GitHub"
API_BASE = "https://api.github.com"
PER_PAGE = 100
GIT_TIMEOUT = 600          # مهلة استنساخ المستودع الواحد (ثوانٍ)
API_TIMEOUT = 30           # مهلة طلبات API (ثوانٍ)

SCRIPT_DIR = Path(__file__).resolve().parent
LOG_DIR = SCRIPT_DIR / "logs"
LOG_FILE = LOG_DIR / "repo_downloader.log"
LAST_RUN_FILE = LOG_DIR / "repo_downloader_last_run.json"


# ── السجل ──────────────────────────────────────────────────────────────
def log(message: str, level: str = "INFO") -> None:
    """طباعة رسالة وإلحاقها بملف السجل (بلا أي أسرار)."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{stamp}] [{level}] {message}"
    print(line, flush=True)
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass  # تعذر الكتابة لا يوقف العمل


# ── التوكن ─────────────────────────────────────────────────────────────
def get_token(interactive: bool = True) -> str | None:
    """GITHUB_TOKEN ثم gh auth token ثم مطالبة (CLI فقط). لا يُسجَّل أبدًا."""
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if tok:
        log("توكن من GITHUB_TOKEN (بيئة)")
        return tok
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True,
                             text=True, timeout=10)
        tok = out.stdout.strip()
        if out.returncode == 0 and tok:
            log("توكن من gh auth token")
            return tok
    except (subprocess.TimeoutExpired, FileNotFoundError):
        pass
    if interactive and sys.stdin.isatty():
        try:
            tok = getpass.getpass(
                "توكن GitHub (اتركه فارغًا للمستودعات العامة فقط): ").strip()
            if tok:
                return tok
        except (EOFError, KeyboardInterrupt):
            print()
    return None


# ── واجهة GitHub API ───────────────────────────────────────────────────
def api_get(url: str, token: str | None) -> dict | list:
    """طلب GET مع ترقيم صفحات يدوي عند المستدعي. يرفع RuntimeError برسالة عربية."""
    req = urllib.request.Request(url)
    req.add_header("User-Agent", f"repo-downloader/{DEFAULT_OWNER}")
    req.add_header("Accept", "application/vnd.github+json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=API_TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            detail = exc.read().decode("utf-8", "replace")[:200]
            if "rate limit" in detail.lower():
                raise RuntimeError("تجاوزت حد طلبات API — انتظر قليلًا أو استخدم توكنًا صالحًا.")
            raise RuntimeError(f"توكن غير صالح أو مرفوض (HTTP {exc.code}).")
        raise RuntimeError(f"طلب API فشل: HTTP {exc.code}")
    except urllib.error.URLError as exc:
        raise RuntimeError(f"تعذر الوصول إلى GitHub: {exc.reason}") from exc


def fetch_all_repos(owner: str, token: str | None) -> list[dict]:
    """كل مستودعات الحساب (بالتوكن: الخاصة أيضًا) عبر ترقيم الصفحات."""
    repos: list[dict] = []
    if token:
        base = f"{API_BASE}/user/repos?affiliation=owner&sort=full_name&per_page={PER_PAGE}&page="
    else:
        base = f"{API_BASE}/users/{owner}/repos?sort=full_name&per_page={PER_PAGE}&page="
    page = 1
    while True:
        batch = api_get(base + str(page), token)
        if not isinstance(batch, list):
            raise RuntimeError("استجابة API غير متوقعة (ليست قائمة).")
        repos.extend(batch)
        if len(batch) < PER_PAGE:
            break
        page += 1
        if page > 50:  # حارس صارخ: 5000+ مستودع غير متوقع
            break
    fields = ("name", "private", "archived", "fork", "html_url",
              "description", "updated_at", "default_branch")
    clean = []
    for r in repos:
        if not isinstance(r, dict) or "name" not in r:
            continue
        clean.append({k: r.get(k) for k in fields})
    return clean


# ── الفحص المحلي ───────────────────────────────────────────────────────
def scan_local(root: Path) -> tuple[set[str], set[str]]:
    """أسماء المجلدات الموجودة: (مستودعات git فعلية، مجلدات بلا .git)."""
    git_dirs: set[str] = set()
    plain_dirs: set[str] = set()
    if not root.exists():
        return git_dirs, plain_dirs
    for entry in sorted(root.iterdir()):
        if entry.is_dir() and not entry.name.startswith("."):
            (git_dirs if (entry / ".git").exists() else plain_dirs).add(entry.name)
    return git_dirs, plain_dirs


def compute_new(repos: list[dict], root: Path,
                skip_archived: bool = False, skip_forks: bool = False) -> tuple[list[dict], list[str]]:
    """الجديد فقط = غير موجود محليًا. الموجود يُتخطى دائمًا (سلوك صارم)."""
    git_dirs, plain_dirs = scan_local(root)
    new, skipped = [], []
    for r in repos:
        name = r["name"]
        if name in git_dirs or name in plain_dirs:
            skipped.append(name)          # موجود → لا إعادة تنزيل إطلاقًا
            continue
        if skip_archived and r.get("archived"):
            continue
        if skip_forks and r.get("fork"):
            continue
        new.append(r)
    return new, skipped


# ── الاستنساخ ──────────────────────────────────────────────────────────
def clone_repo(repo: dict, root: Path, shallow: bool = False) -> tuple[bool, str]:
    """استنساخ مستودع جديد. لا توكن في عنوان URL — يعتمد مساعد بيانات git/gh لديك."""
    root.mkdir(parents=True, exist_ok=True)
    dest = root / repo["name"]
    if dest.exists():                     # حارس سباق: ظهر بين الفحص والتنفيذ
        return False, "موجود فعلًا — تخطي (لا كتابة فوق)"
    cmd = ["git", "clone"]
    if shallow:
        cmd += ["--depth", "1"]
    cmd += [repo["html_url"] + ".git", str(dest)]
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=GIT_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        subprocess.run(["rm", "-rf", str(dest)], check=False)
        return False, f"تجاوزت المهلة ({GIT_TIMEOUT}ث) — حذف نسخة غير مكتملة"
    except FileNotFoundError:
        return False, "git غير مثبت"
    if proc.returncode == 0:
        return True, "تم"
    # تنظيف جزئي ثم الإبلاغ (مستودع خاص بلا بيانات اعتماد محليًا مثلًا)
    subprocess.run(["rm", "-rf", str(dest)], check=False)
    tail = (proc.stderr or proc.stdout).strip().splitlines()
    return False, tail[-1] if tail else f"git clone فشل ({proc.returncode})"


# ── أدوات مساعدة ───────────────────────────────────────────────────────
def parse_selection(text: str, count: int) -> set[int]:
    """«1,3-5» → {1,3,4,5} (أرقام من 1 إلى count)."""
    chosen: set[int] = set()
    for part in text.replace("،", ",").split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*[-–]\s*(\d+)", part)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            chosen.update(range(max(1, lo), min(count, hi) + 1))
        elif part.isdigit() and 1 <= int(part) <= count:
            chosen.add(int(part))
        else:
            raise ValueError(f"اختيار غير مفهوم: {part}")
    return chosen


def flag_badges(repo: dict) -> str:
    marks = []
    if repo.get("private"):
        marks.append("🔒")
    if repo.get("archived"):
        marks.append("📦")
    if repo.get("fork"):
        marks.append("🍴")
    return " ".join(marks)


def save_last_run(summary: dict) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        summary["saved_at"] = datetime.now(timezone.utc).isoformat()
        LAST_RUN_FILE.write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                 encoding="utf-8")
    except OSError:
        pass


def fmt_date(iso: str | None) -> str:
    return (iso or "?")[:10]


# ── الواجهة الطرفية المرقّمة ───────────────────────────────────────────
def run_cli(args: argparse.Namespace) -> int:
    token = get_token(interactive=not args.dry_run)
    mode = "خاص+عام (توكن)" if token else "عام فقط (بلا توكن)"
    log(f"جلب قائمة المستودعات لـ {args.owner} — {mode}")
    try:
        repos = fetch_all_repos(args.owner, token)
    except RuntimeError as exc:
        print(f"✖ {exc}")
        return 2
    root = Path(args.root).expanduser()
    new, skipped = compute_new(repos, root, args.skip_archived, args.skip_forks)
    print(f"\nالحساب: {len(repos)} مستودعًا | محليًا {root}: "
          f"موجود ومتخطى {len(skipped)} | **جديد {len(new)}**\n" + "─" * 64)
    for i, r in enumerate(new, 1):
        desc = (r.get("description") or "")[:46]
        print(f"{i:>3}. {r['name']:<34} {flag_badges(r):<6} {fmt_date(r.get('updated_at'))}  {desc}")
    print("─" * 64)
    save_last_run({"owner": args.owner, "root": str(root), "total": len(repos),
                   "skipped_existing": len(skipped), "new": [r["name"] for r in new],
                   "mode": "list"})
    if not new:
        print("✓ لا مستودعات جديدة — كل شيء موجود محليًا.")
        return 0
    if args.list_only or args.dry_run:
        print("(وضع عرض فقط — لم يُحمَّل شيء)")
        return 0

    targets: list[dict] = []
    if args.all and not args.select:
        targets = new
    elif args.select:
        try:
            idx = parse_selection(args.select, len(new))
        except ValueError as exc:
            print(f"✖ {exc}")
            return 2
        targets = [new[i - 1] for i in sorted(idx)]
    else:
        while True:
            try:
                print(f"\n1) تحميل كل الجديد ({len(new)})   2) اختيار بالأرقام   "
                      "3) إعادة الفحص   0) خروج")
                choice = input("اختيار [1/2/3/0، Enter=1]: ").strip() or "1"
            except (EOFError, KeyboardInterrupt):
                print("\nانقطع الإدخال — لم يُحمَّل شيء.")
                return 0
            if choice == "0":
                print("وداعًا — لم يُحمَّل شيء.")
                return 0
            if choice == "3":
                return run_cli(args)
            if choice == "1":
                targets = new
                break
            if choice == "2":
                sel = input(f"أرقام (مثال 1,3-5 من {len(new)}): ").strip()
                try:
                    idx = parse_selection(sel, len(new))
                except ValueError as exc:
                    print(f"✖ {exc}")
                    continue
                if not idx:
                    print("لا اختيار صالح — أعد المحاولة.")
                    continue
                targets = [new[i - 1] for i in sorted(idx)]
                break
            print("اختيار غير معروف.")

    print()
    ok_count = fail_count = 0
    results = []
    for i, r in enumerate(targets, 1):
        print(f"[{i}/{len(targets)}] استنساخ {r['name']} …", flush=True)
        ok, msg = clone_repo(r, root, args.shallow)
        tag = "✓" if ok else "✖"
        print(f"    {tag} {msg}")
        (results.append({"name": r["name"], "ok": True, "msg": msg}) if ok
         else results.append({"name": r["name"], "ok": False, "msg": msg}))
        ok_count, fail_count = ok_count + ok, fail_count + (not ok)
    save_last_run({"owner": args.owner, "root": str(root), "targets": len(targets),
                   "downloaded": ok_count, "failed": fail_count,
                   "results": results, "mode": "download"})
    print(f"\nالخلاصة: نُزّل {ok_count} | فشل {fail_count} | التفاصيل: {LAST_RUN_FILE}")
    print(f"السجل الكامل: {LOG_FILE}")
    return 0 if fail_count == 0 else 3


# ── الواجهة الرسومية (tkinter اختياري) ─────────────────────────────────
def run_gui(args: argparse.Namespace) -> int:
    try:
        import queue
        import threading
        import tkinter as tk
        from tkinter import ttk, messagebox
    except Exception:
        return -1  # لا tkinter → يستدعي المشغّل الوضع الطرفي

    class App(tk.Tk):
        def __init__(self) -> None:
            super().__init__()
            self.title(f"منزّل المستودعات — {args.owner}")
            self.geometry("940x600")
            self.queue: "queue.Queue[tuple[str, object]]" = queue.Queue()
            self.repos: list[dict] = []
            self.token: str | None = None
            self.busy = False
            head = ttk.Frame(self, padding=8); head.pack(fill="x")
            ttk.Label(head, text=f"الحساب: {args.owner}   المجلد: {args.root}",
                      wraplength=900).pack(anchor="w")
            bar = ttk.Frame(self, padding=(8, 0)); bar.pack(fill="x")
            self.b_scan = ttk.Button(bar, text="١ إعادة الفحص", command=self.scan)
            self.b_all = ttk.Button(bar, text="٢ تحميل كل الجديد", command=lambda: self.download(None))
            self.b_sel = ttk.Button(bar, text="٣ تحميل المحدد", command=lambda: self.download("sel"))
            self.b_quit = ttk.Button(bar, text="خروج", command=self.destroy)
            for b in (self.b_scan, self.b_all, self.b_sel, self.b_quit):
                b.pack(side="right", padx=4)
            mid = ttk.Frame(self); mid.pack(fill="both", expand=True)
            cols = ("num", "name", "flags", "updated", "desc")
            self.tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended")
            for cid, txt, w, anchor in (
                    ("num", "#", 46, "center"), ("name", "المستودع", 240, "w"),
                    ("flags", "خصائص", 70, "center"), ("updated", "آخر تحديث", 92, "center"),
                    ("desc", "الوصف", 420, "w")):
                self.tree.heading(cid, text=txt)
                self.tree.column(cid, width=w, anchor=anchor)
            vsb = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
            self.tree.configure(yscrollcommand=vsb.set)
            self.tree.pack(side="left", fill="both", expand=True)
            vsb.pack(side="right", fill="y")
            self.status = ttk.Label(self, text="اضغط «إعادة الفحص» للبدء", padding=6,
                                    anchor="w"); self.status.pack(fill="x")
            self.b_scan.invoke()

        # ── تفاعل الخيط الرئيسي مع خيط العمل عبر queue ──
        def set_busy(self, busy: bool, note: str = "") -> None:
            self.busy = busy
            state = "disabled" if busy else "normal"
            for b in (self.b_scan, self.b_all, self.b_sel):
                b.configure(state=state)
            self.status.configure(text=note or self.status["text"])

        def scan(self) -> None:
            if self.busy:
                return
            self.set_busy(True, "جلب القائمة من GitHub …")
            threading.Thread(target=self._scan_worker, daemon=True).start()

        def _scan_worker(self) -> None:
            try:
                if self.token is None:
                    self.token = get_token(interactive=False)
                repos = fetch_all_repos(args.owner, self.token)
                new, skipped = compute_new(repos, Path(args.root).expanduser(),
                                           args.skip_archived, args.skip_forks)
                self.queue.put(("scan", (repos, new, skipped)))
            except Exception as exc:  # noqa: BLE001 — عرض أخطاء الشبكة في الواجهة
                self.queue.put(("error", str(exc)))

        def download(self, which) -> None:
            if self.busy:
                return
            if which == "sel":
                sel = [int(self.tree.item(i, "values")[0]) for i in self.tree.selection()]
                if not sel:
                    messagebox.showinfo("منزّل المستودعات", "حدّد صفًّا واحدًا على الأقل (Ctrl/Shift للجمع).")
                    return
                targets = [self.repos[n - 1] for n in sorted(sel)]
            else:
                targets = list(self.repos)
            if not targets:
                messagebox.showinfo("منزّل المستودعات", "لا جديد لتحميله — كل شيء موجود محليًا.")
                return
            if not messagebox.askyesno("تأكيد", f"استنساخ {len(targets)} مستودعًا جديدًا؟"):
                return
            self.set_busy(True, f"تحميل 0/{len(targets)} …")
            threading.Thread(target=self._dl_worker, args=(targets,), daemon=True).start()

        def _dl_worker(self, targets: list[dict]) -> None:
            results = []
            for i, r in enumerate(targets, 1):
                self.queue.put(("progress", (i, len(targets), r["name"])))
                ok, msg = clone_repo(r, Path(args.root).expanduser(), args.shallow)
                results.append({"name": r["name"], "ok": ok, "msg": msg})
            self.queue.put(("done", results))

        def pump(self) -> None:
            try:
                while True:
                    kind, payload = self.queue.get_nowait()
                    if kind == "scan":
                        repos, new, skipped = payload
                        self.repos = new
                        self.tree.delete(*self.tree.get_children())
                        for i, r in enumerate(new, 1):
                            self.tree.insert("", "end", values=(
                                i, r["name"], flag_badges(r),
                                fmt_date(r.get("updated_at")), (r.get("description") or "")[:70]))
                        self.set_busy(False, f"الحساب {len(repos)} | موجود (تخطي) {len(skipped)} | جديد {len(new)}")
                    elif kind == "progress":
                        i, total, name = payload
                        self.status.configure(text=f"تحميل {i}/{total}: {name} …")
                    elif kind == "done":
                        results = payload
                        ok = sum(1 for r in results if r["ok"])
                        self.set_busy(False, f"نُزّل {ok}/{len(results)} — التفاصيل في {LOG_FILE.name}")
                        self.scan()
                    elif kind == "error":
                        self.set_busy(False)
                        messagebox.showerror("منزّل المستودعات", str(payload))
            except queue.Empty:
                pass
            self.after(120, self.pump)

    app = App()
    app.pump()
    app.mainloop()
    return 0


# ── المدخل ─────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="منزّل المستودعات الجديدة فقط من GitHub")
    p.add_argument("--root", default=DEFAULT_ROOT, help=f"مجلد المستودعات المحلي (افتراضي: {DEFAULT_ROOT})")
    p.add_argument("--owner", default=DEFAULT_OWNER, help=f"صاحب الحساب (افتراضي: {DEFAULT_OWNER})")
    p.add_argument("--cli", action="store_true", help="واجهة الطرفية إجباريًا")
    p.add_argument("--list-only", action="store_true", help="عرض الجديد فقط دون تحميل")
    p.add_argument("--dry-run", action="store_true", help="كالـ--list-only مع تجاهل مطالبة التوكن")
    p.add_argument("--all", action="store_true", help="تحميل كل الجديد دون تفاعل")
    p.add_argument("--select", metavar="N[,N-M]", help="تحميل بالأرقام، مثال: 1,3-5")
    p.add_argument("--shallow", action="store_true", help="استنساخ سطحي --depth 1")
    p.add_argument("--skip-archived", action="store_true", help="تجاهل المؤرشفة")
    p.add_argument("--skip-forks", action="store_true", help="تجاهل الشوكات")
    return p


def main() -> int:
    args = build_parser().parse_args()
    # أي علم صريح = وضع طرفية مباشر (اختبار/أتمتة)
    if args.cli or args.list_only or args.dry_run or args.all or args.select:
        return run_cli(args)
    # مطلق بلا أعلام (قائمة ابدأ أو طرفية) → الرسومية أولًا ثم طرفية إن تعذرت
    rc = run_gui(args)
    if rc != -1:
        return rc
    log("tkinter غير متاح — التحويل للواجهة الطرفية", "WARN")
    if sys.stdin.isatty():
        return run_cli(args)
    print("✖ لا واجهة رسومية ولا طرفية تفاعلية — شغّل repo_downloader_launcher.sh")
    return 4


if __name__ == "__main__":
    sys.exit(main())
