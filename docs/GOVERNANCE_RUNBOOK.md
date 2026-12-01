# دفتر إجراءات حوكمة المستودعات (GOVERNANCE RUNBOOK)

> المصدر: جلسة Gemini ‏2026-11-30 (المزامنة والحوكمة) — مستخلص وموثّق في بيئة
> العمل، السكربتات المذكورة بجانب هذا الملف مرجعية فُحصت صياغيًا (AST) ولم
> تُختبر تشغيليًا بعد على جهاز الإنتاج.

سلسلة إجراءات قابلة للتكرار لفحص ومزامنة وتنظيف مجلد المستودعات المحلي
(`/home/xorthomson/02_Projects/GitHub`). القاعدة الذهبية: **المعاينة قبل
التنفيذ** (`--dry-run` أولًا دائمًا).

## 1) التدقيق الشامل — audit_repos.py

يفحص كل مستودع: حالة العمل المحلية (dirty)، الفروع المحلية والبعيدة،
الملفات الكبيرة أكبر من حد قابل للتخصيص، والملفات/المجلدات غير المرغوبة
(أرشيفات، venv، كاش، امتدادات ثقيلة). النتيجة في `/tmp/repos_audit.json`.

```bash
python3 audit_repos.py --root /home/xorthomson/02_Projects/GitHub --max-mb 50
python3 audit_repos.py --help          # كل الخيارات
```

**Verification:** يُطبع ملخص لكل مستودع ويُكتب JSON كامل؛ لا أخطاء صلاحيات.

## 2) القائمة النظيفة — repo_control_center.py

يعيد الفحص ويستخرج قائمة المستودعات «الجاهزة للمزامنة» فقط:

```bash
python3 repo_control_center.py --root /home/xorthomson/02_Projects/GitHub --action extract-clean
```

**Verification:** يتحدث `/tmp/repos_audit.json` و`/tmp/clean_repos.txt` وتظهر
المستودعات التي أصبحت نظيفة.

## 3) المزامنة المقيّدة — repo_sync.py

اختيار تفاعلي بالأرقام (1 = pull، 2 = push، 3 أو Enter = skip) مع تأكيد
y/n، معالجة `subprocess.TimeoutExpired`، تعطيل مطالبات الإدخال
(`GIT_TERMINAL_PROMPT=0`)، مهلة افتراضية 180 ثانية، وتقييد بالنطاق:

```bash
python3 repo_sync.py --repos-file /tmp/clean_repos.txt --timeout 180 --dry-run
python3 repo_sync.py --only-repos omni-medical-suite intelli-file-manager --dry-run
python3 repo_sync.py --repos-file /tmp/clean_repos.txt          # فعلي
```

**Verification:** تُطبع حالة كل مستودع (up-to-date / synced / skipped) دون
توقف الباقة عند تعثر أحدها.

## 4) تعارضات السحب (pull) — التسلسل الآمن

```bash
git -C <repo> status -s                 # افحص التعديلات أولًا
git -C <repo> stash push -u -m "wip-before-sync"
git -C <repo> stash pop                 # أو أعد الالتزام إن كانت مكتملة
git diff --name-only --diff-filter=U    # إن ظهرت تعارضات
git add <resolved-file> && git rebase --continue   # أو: git reset --merge للتراجع
```

**Verification:** `git status -s` نظيف و`git diff --stat` يعرض فقط المقصود.

## 5) مستودعات بلا التزامات (unborn HEAD — مثل handwriting-notes)

أبقِه خارج المزامنة حتى يجهز؛ وإن كان جاهزًا لبدء السجل أنشئ أول التزام
محليًا ثم أعد التدقيق. الفحص الآمن (لا يفشل على HEAD غير المولود):

```bash
git -C <repo> status -s && git -C <repo> remote -v
```

## 6) عزل المكررات والثقيل — quarantine_duplicates.py

**شغّله dry-run الافتراضي أولًا وراجع القائمة** — النقل يحرّك من
`~/Downloads` إلى `/tmp/downloads_quarantine` ولا يحذف شيئًا حتى تؤكد:

```bash
python3 quarantine_duplicates.py --downloads ~/Downloads --dry-run
python3 quarantine_duplicates.py --downloads ~/Downloads        # فعلي
head -n 30 /tmp/downloads_duplicates.json
```

يكتشف أنماط `name(1).py` / `name (2).zip` / `name_copy.py` ويقارن البصمات.
ملحق `_prefer_existing_over_candidate` (ملف addendum بجانبه) يضيف سياسة
تفضيل النسخة القائمة على المرشحة — ادمجه ثم أعد الفحص.

## 7) النقل الآمن للمتفرقات — discover_and_stage.py

يفحص مسارات مرشحة ويقارنها بمجلدات المستودعات، وينسخ الجديد/المحدّث فقط
(بالبصمة) إلى مجلد معاينة أو المستودع الهدف بعد تأكيدك. يستبعد الأرشيفات
وحزم Git (`.zip .bundle .tar .gz .xz .7z .rar .bz2` وتطبيع `.git.bundle`
و`.tar.gz`) كي لا تتسرب أرشيفات خام إلى المستودعات:

```bash
python3 discover_and_stage.py --stage-dir /tmp/stage --scan-roots ~/Downloads
```

## 8) الأتمتة الدورية — systemd --user

وحدتان تحت `systemd/` هنا: خدمة oneshot (audit ← extract-clean ←
dry-run-sync) ومؤقت كل 6 ساعات. التثبيت:

```bash
mkdir -p ~/.config/systemd/user
cp systemd/repo-audit-preview.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now repo-audit-preview.timer
journalctl --user -u repo-audit-preview.service -n 50
```

**Verification:** `systemctl --user list-timers` يعرض المؤقت بالجدولة
المتوقعة، والسجل يظهر أول تشغيل نجاح.
