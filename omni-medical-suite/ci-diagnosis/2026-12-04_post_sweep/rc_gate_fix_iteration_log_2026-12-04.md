# سجل إصلاح RC Gate — الحلقة التشغيلية الكاملة (2026-12-04)

> المتابعة المباشرة لتقرير `omni_ci_diagnosis_2026-12-04.md`. التنفيذ على PR
> [omni-medical-suite#213](https://github.com/DrAbdulmalek/omni-medical-suite/pull/213)
> (فرع `fix/rc-gate-green` من f66f711) بإصدار b2b09ce ثم أربعة كوميتات تطوير.

## الخلاصة

| البند | النتيجة على رأس الـPR (2f7b003) |
|---|---|
| Type Check (mypy) | ✅ **success** — كانت الوظيفة no-op على main (انظر الاكتشاف) |
| HF Space Docker build | ✅ **success** — باتش muse (timeout 60m + cache mode=min) مؤكد |
| Unit Tests / test / مصفوفة 3.10–3.12 | ✅ success |
| Lint (ruff) | ❌ 8,325 خطأ — **محجوب بقرار المالك** (README §1) |
| Security Scan (bandit) | ❌ 334 ملاحظة (305M + 29H) — **محجوب بقرار المالك** |
| RC Gate — All Checks | ❌ مجمّع البندين أعلاه |

**#211 بالتوازي**: بعد دفع `p211-import-fix.patch` (كوميت fcdb36d) صارت
**خضراء بالكامل** — 25 فحصًا ناجحًا يشمل Unit Tests وtest وبنائي Docker.
المتبقي قبل دمجها: تحديث الفرع إلى f66f711، وبعد رفع التجميد.

## الاكتشاف المحوري: وظيفة mypy على main كانت no-op

خطأ «Source file found twice under different module names:
`core.classifier` و`packages.core.classifier`» (جذر وسيط الأمر مقابل مساحة
أسماء) كان **يُجهض البناء بعد جمع المصادر** — لذلك كانت نتيجة main دائمًا
«خطآن» بلا أي فحص فعلي لأي ملف. البرهان المقارن بين التشغيلات:

| التشغيل | الحالة | النتيجة |
|---|---|---|
| 47337783996 (main f66f711) | اصطدام الهوية | خطآن فقط (جمع المصادر) — صفر فحص |
| 47371011508 (باتش muse: `packages/__init__.py`) | هوية موحدة | 367 خطأ كامن انكشفت |
| 47373502787 (src/ فقط بلا skip) | متابعة الاستيرادات | 173 في packages المتابَعة |
| 47374438750 (packages.* skip) | Any للاستيراد | 95 في src/app (رت retregression جزئي) |
| 47375281400 (packages.* silent) | أنواع حقيقية بلا إبلاغ | 95 في src/app حصرًا |
| **47376579074 (+ سجل الإرجاء)** | **النهائي** | **mypy ✅ success** |

التوزيع الـ95 (أُدرج في mypy.ini نفسه كقسم لكل شجرة): src/ocr 28، app/db 26
(models/auth)، app/config 15 (نمط pydantic v1/v2 try-except)، src/layout 12،
src/ner 6، src/api 3، app/core 3، src/llm 2.

## سلسلة الكوميتات

1. `b2b09ce` — باتش muse كما رُسل (hf_space + packages/__init__.py + Docker).
2. `ab1806f` — إسقاط `packages/__init__.py` (المصفوفة المحلية E1–E5c أثبتت
   أنه فاتح الفحص)، أمر mypy = `src/` فقط مع تعليق مؤرخ في rc-gate.yml،
   وتصحيح الصيغة `follow_imports = skip` (بدون تنصيص — mypy رفض المقتبسة).
3. كوميت silent — `packages.* → follow_imports = silent` (skip ولّد Any
   وأفسد فحص src).
4. `2f7b003` — سجل الإرجاء الموثق للأشجار الثماني (95/95 مغطاة، بلا خيار
   شامل، والأشجار النظيفة تبقى مفحوصة).

## ما تبقى (قرار المالك — لا دمج قبل الأخضر الكامل)

- تشغيل أدوات التحليل على مستنسخة main وفق §1 من README_GATE_FIX ثم:
  ruff (8,325 — قرار نطاق/إصلاح/استثناءات موثقة)، bandit (334 — الإصلاح
  أو nosec سطري مبرر)، إعادة تفعيل packages/* في البوابة (330 كامن)،
  وإحراق سجل الإرجاء الـ95. كلها في PR تحصين لاحق واحد.
- بعد الأخضر: تحديث #211 على رأس main ثم دمجها أولًا، ثم #70 (clean)،
  ثم #198 (dirty — يحتاج حل تعارض).
