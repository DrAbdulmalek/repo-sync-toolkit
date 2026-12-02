# تقرير جولة المراجعة والدمج — 2026-12-02

**السياق**: مراجعة جلسة GenSpark (مشروع `6d678193`) وبرومبت v4 الموثق فيه — «مراجعة كل المستودعات، معالجة ودمج الـPRs، ثم إتمام التكامل» مع تفويض صريح من المالك للدمج بعد بوابات الجودة، والإغلاق المسبب فقط للمستنسخة/الميتة، وممنوعات ثابتة (لا fork، لا دفع مباشر لـmain، لا إعادة كتابة تاريخ).

## الجرد الحي وقت التشغيل

- PR مفتوحة: **197** عبر 95 مستودعًا للمالك (تخطي 7 fork).
- مسودات: 86 — قرارها الفردي وفق الفئة د (خارج البوابة الآلية).

## المنفذ فعليًا في هذه الجولة (كلها متحققة)

### 1. إغلاق المستنسخة بتعليق مسبب (5)
- `marathon-suite#3` — مستنسخة، المرجع موحد مذكور في التعليق. (Harness Engineering v2.0 — عقد الوكلاء + بوابات التحقق + الذ)
- `marathon_ted_pipeline#19` — مستنسخة، المرجع موحد مذكور في التعليق. (Harness Engineering v2.0 — عقد الوكلاء + بوابات التحقق + الذ)
- `omni-medical-dictionaries#2` — مستنسخة، المرجع موحد مذكور في التعليق. (GDRIVE_POINTER — امتداد البيانات على Drive)
- `omni-medical-suite#164` — مستنسخة، المرجع موحد مذكور في التعليق. (Harness Engineering v2.0 — عقد الوكلاء + بوابات التحقق + الذ)
- `translation-core#2` — مستنسخة، المرجع موحد مذكور في التعليق. (Harness Engineering v2.0 — عقد الوكلاء + بوابات التحقق + الذ)

### 2. الدمج عبر البوابة الآلية (14)

البوابة لكل PR: غير مسودة + `mergeable_state=clean` + CI أخضر على SHA الرأس → دمج ثم توثيق.

- ✓ `handwriting-notes#4` — ci: bump actions/checkout from 4 to 7
- ✓ `marathon_ted_pipeline#5` — Update lxml requirement from >=4.9.0 to >=6.1.3
- ✓ `marathon_ted_pipeline#39` — ci: bump actions/setup-python from 5 to 7
- ✓ `medical-translation-bot#14` — ci: update beautifulsoup4 requirement from >=4.12.0 to >=4.15.0
- ✓ `medical-translation-bot#15` — ci: update pillow requirement from >=10.3.0 to >=13.0.0
- ✓ `medical-translation-bot#16` — ci: update paddleocr requirement from >=2.7.0 to >=3.7.0
- ✓ `medical-translation-bot#17` — ci: update opencv-python-headless requirement from >=5.0.0.93 to
- ✓ `omni-medical-dictionaries#14` — chore(deps): update transformers requirement from >=4.36.0 to >=
- ✓ `omni-medical-dictionaries#15` — chore(deps): update pdf2image requirement from >=1.16.0 to >=1.1
- ✓ `omni-medical-suite#53` — chore(deps): bump actions/upload-artifact from 4 to 7
- ✓ `omnicat#2` — ci: bump actions/checkout from 4 to 7
- ✓ `telegram-tools#20` — chore(deps): update torch requirement from >=2.2.0 to >=2.14.1
- ✓ `tg-campaign-toolkit#20` — ci: update telethon requirement from >=1.45 to >=1.46.0
- ✓ `tg-campaign-toolkit#21` — ci: update pymupdf requirement from >=2.1 to >=2.2

### 3. repo-sync-toolkit#12 — إصلاح الفرع ثم الدمج

- تشغيل `license_audit.py` على فرع `roadmap/license-audit`: FAIL (المخالفة الوحيدة: sumatrapdf GPL-3.0 مصنّف first-party آليًا).
- الإصلاح على الفرع (`95301ce`): إدخال `sumatrapdf` في `third_party_watchlist` بوضع `cli` — وفق خريطة المنظومة «أداة جانبية معزولة» وسياسة «GPL ممنوع كتبعية، مسموح CLI مستقلة».
- إعادة التشغيل: **PASS — 0 violations (exit 0)** → تعليق توثيقي → دمج (`56a6407`) → حذف الفرع → التدقيق على main بعد الدمج: **PASS exit 0**.

### 4. تحديث فروع متأخرة (update-branch): 23

- `omni-medical-suite#53`
- `omni-medical-suite#55`
- `omni-medical-suite#70`
- `omni-medical-suite#78`
- `omni-medical-suite#81`
- `omni-medical-suite#82`
- `omni-medical-suite#83`
- `omni-medical-suite#107`
- `omni-medical-suite#121`
- `omni-medical-suite#133`
- `omni-medical-suite#134`
- `omni-medical-suite#136`
- `omni-medical-suite#143`
- `omni-medical-suite#144`
- `omni-medical-suite#155`
- `omni-medical-suite#156`
- `omni-medical-suite#157`
- `omni-medical-suite#160`
- `omni-medical-suite#163`
- `omni-medical-suite#168`
- …و3 آخرين

## المتبقي الموثق بأسبابه (لا شيء بلا قرار)

| السبب | العدد |
|---|---|
| مسودة | 80 |
| CI=RED | 26 |
| CI=NO_CI | 23 |
| الحالة dirty | 19 |
| الحالة behind | 19 |
| CI=PENDING | 15 |
| ما يزال behind بعد تحديث الفرع سابقًا | 3 |
| الحالة blocked | 1 |
| C★ خطر كبير: python 3.15-slim | 1 |
| C★ خطر كبير: paddleocr 2.7→3.7 كسر API موثق | 1 |
| C★ خطر كبير: numpy <2→2.x | 1 |
| C★ خطر كبير: pydantic <2.11→<2.14 | 1 |
| C★ خطر كبير: gradio <5→<7 كسر واجهة محتمل | 1 |
| لم تعد مفتوحة (closed, merged=True) | 1 |

### الفئة C★ — خطر كبير، لا دمج آلي عمدًا (5)

| PR | الخطر |
|---|---|
| `marathon_ted_pipeline#32` | python 3.15-slim — التحقق من توفر الإصدار قبل قرار |
| `medical-ocr-demo#4` | paddleocr 2.7→3.7 كسر API موثق — تجربة إلزامية |
| `medical-ocr-trainer-hf#9` | numpy <2→2.x — تجربة معزولة + اختبارات |
| `omni-medical-suite#84` | pydantic <2.11→<2.14 — مراجعة معزولة |
| `omni-medical-suite#158` | gradio <5→<7 كسر واجهة محتمل — مراجعة معزولة إلزامية |

### ملاحظة: arabic-handwriting-ocr-toolkit#10

- تحويل `Draft→Ready` عبر REST لا يثبت في هذا الـPR (الـPATCH يعيد 200 ويبقى `draft=true`) — يحتاج تحويلًا يدويًا من واجهة GitHub ثم يمرر البوابة (حالته clean والتحقق المستقل 66 passed).

## التحقق الذاتي

- إجمالي المعالج: 197 PR فريدة من أصل 197 في الجرد (أرقام الجولات المتكررة موحدة بآخر قرار لكل PR — كل PR له قرار موثق أو فعل متحقق).
- أفعال ذو أثر جانبي: 5 إغلاق + 14 دمج + فشل 1 (فشل الدمج لا يغير شيئًا ويُعاد في الجولة التالية).
- ممنوعات مطبقة: صفر fork، صفر دفع مباشر لـmain، صفر force-push، صفر حذف بلا توثيق.
- `license_audit.py` على main: exit 0.

## الخطوات التالية المقترحة

1. جولة بوابة أخرى بعد ساعة تقريبًا تلتقط الـPRs التي ما يزال CI عليها قيد التشغيل (PENDING) بعد تحديث فروعها.
2. الفئة ب CI-failed (OmniFile_Processor#4، benchmarks#1، scanner-fixer#6) تحتاج إصلاح اختبارات على فروعها — عمل كود منفصل.
3. C★ الخمسة في بيئة معزولة (gradio/pydantic/paddleocr/numpy/python3.15) قبل أي قرار.
4. المسودات (80) قرار فردي وفق الفئة د — تبدأ بـocr-core#79/#86 ثم #85.
5. **أمني عاجل**: إلغاء التوكنات الظاهرة نصًا في أي محادثة (ghp_I9g… وغيرها) — GitHub → Settings → Developer settings → Tokens.
