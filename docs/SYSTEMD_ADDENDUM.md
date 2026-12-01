# ملحق systemd لمركز التحكم (REPO CONTROL CENTER — SYSTEMD ADDENDUM)

طلب الدمج في المحادثة: «أضف الثوابت والدوال التالية إلى repo_control_center.py
وادمجها في print_menu وinteractive_loop وparse_args».

## 1) الثوابت والدوال — `systemd_addendum.py` (بجانب هذا الملف)

يُلحق محتواه في أعلى المستودع بعد الاستيرادات (يترجم مستقلًا كتحقق سريع):

```python
SYSTEMD_USER_DIR = Path.home() / ".config/systemd/user"
```

مع دوال التثبيت/التفعيل التي تولّد الخدمة والمؤقت تحت `~/.config/systemd/user/`
بنفس محتوى `systemd/repo-audit-preview.{service,timer}`.

## 2) الشظايا الأربع ومواضع الدمج

### أ) قائمة الطرفية — في `print_menu` أضف الخيار السابع:
```python
    print("7) إنشاء وتفعيل وحدة systemd --user للمعاينة التلقائية")
```

### ب) حلقة التفاعل — في `interactive_loop` أضف الفرع:
```python
    elif choice == "7":
        # استدعاء دوال التثبيت/التفعيل من systemd_addendum ثم طباعة النتيجة
```

### ج) المفسّر — في `parse_args` أضف:
```python
    parser.add_argument(
        "--action",
        choices=["audit", "extract-clean", "dry-run-sync", "sync",
                 "systemd-enable"],
        # يسمح بتشغيل التفعيل مباشرة من سطر الأوامر دون القائمة التفاعلية
    )
```

### د) الموزّع — في جسم التنفيذ أضف:
```python
    if args.action == "systemd-enable":
        # كتابة وحدتي الخدمة والمؤقت ثم daemon-reload وenable --now
```

## 3) الوحدات الجاهزة

`systemd/repo-audit-preview.service` (oneshot: audit ← extract-clean ←
dry-run-sync) و`systemd/repo-audit-preview.timer` (كل 6 ساعات، Persistent)
— خطوات التفعيل الكاملة في `GOVERNANCE_RUNBOOK.md` §8.
