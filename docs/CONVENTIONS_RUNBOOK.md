# دليل تشغيل مدقق اتفاقيات المحفظة

[`conventions_checker.py`](../conventions_checker.py) يفحص كل مستودع في
المحفظة على ست نقاط مستمدة من اتفاقيات مستودع telegram-tools التي ثبت
نجاحها في الدمج بعد CI أخضر (PRs #22/#23/#24). الهدف: ألا يُكتشف انحراف
إصدار أو غياب اختبارات **بعد** فتح PR — بل قبل الفحص الحي مباشرة.

## خريطة الفحوص ومصدرها

| الفحص | المصدر (الدرس المطبّق) | الشدة |
|---|---|---|
| `tests` | اختبارات offline حتمية في telegram-tools (162 ✓) وifm (10 ✓) | FAIL |
| `changelog` | Keep a Changelog إلزامي في telegram-tools/ifm | FAIL إن غاب، WARN بلا `## [` |
| `ci` | workflows خضراء قبل أي دمج | WARN |
| `version_sync` | انحراف تكرر مرتين في telegram-tools (pyproject 1.2.1 مع `__version__` 1.4.0/1.5.0) | FAIL |
| `security` | SECURITY.md في كلا المستودعين | WARN |
| `secret_gate` | pre-commit/hook بوابة أسرار (tg-campaign-toolkit من جلسة 09-30) | INFO |

## التشغيل

```bash
# محلياً — يقرأ config/repos.txt ويوسّع مسارات ~/github~ (يتطلب نسخ محلية)
python conventions_checker.py --config config/repos.txt --json audit.json

# وضع --local-root: مسار جذر بديل يحتوي المستودعات باسمها
python conventions_checker.py --local-root /home/z/my-project/repos --only tg-campaign-toolkit

# عن بُعد — بنية الشجرة من GitHub API (بلا فحص تزامن الإصدار)
GITHUB_TOKEN=... python - <<'PY'
import json, urllib.request
from conventions_checker import check_remote_repo
for name in ("telegram-tools", "intelli-file-manager"):
    req = urllib.request.Request(
        f"https://api.github.com/repos/DrAbdulmalek/{name}/git/trees/main?recursive=1",
        headers={"Authorization": f"Bearer {__import__('os').environ['GITHUB_TOKEN']}"})
    print(json.dumps(check_remote_repo(json.load(urllib.request.urlopen(req)), name),
                     ensure_ascii=False, indent=1))
PY
```

## القراءة والخروج

- الخروج JSON: `summary.audited` و`repos_with_fail` ثم `reports[]`.
- رمز الخروج `1` إن كان هناك أي `FAIL` — مناسب كبوابة في سكربتات المزامنة
  (`github-sync.sh` / `master_orchestrator.py`) قبل أي دفعة جماعية.
- المستودعات غير الموجودة محلياً تُسجل `skipped` مع السبب — لا تُفشل الجولة.

## القواعد

1. أي مستودع جديد يدخل المحفظة يُضاف إلى `config/repos.txt` ثم يُدقَّق قبل
   أول PR فيه.
2. الـFAILs تُصلَّح في المستودع نفسه أولاً (اختبارات/CHANGELOG/تزامن نسخة)
   — لا تُخفَّض الشدة تعديلاً على المدقق.
3. المدقق نفسه يخضع لنفس الاتفاقات (له اختبارات وCI وسجل تغييرات) —
   لا استثناء للمدقق.
