# تدقيق ما بعد الدمج — جولة 2026-12-02

**الحالة:** تقرير تدقيق مستقل أولي — لا يجيز دمجًا إضافيًا ولا يثبت سلامة التشغيل السريري.

## 1. نطاق التحقق

أُعيد جلب بيانات PRs الأربعة عشر التي صنّفها تقرير الجولة على أنها دُمجت عبر البوابة، ثم فُحصت رؤوسها (head SHAs) وسجلات GitHub Actions المرتبطة بها. كما فُحص medical-translation-bot#16 على نحو أعمق، وراجعت آلية تدقيق التراخيص في license_audit.py وملف LICENSES.json.

## 2. نتائج الدمج وCI

### 2.1 عمليات الدمج الأربعة عشر

| المستودع | PR | SHA الرأس | نتيجة تشغيل PR |
|---|---:|---|---|
| handwriting-notes | #4 | bb3659b8de02f16cc63c18176a94334b7fb17675 | CI success |
| marathon_ted_pipeline | #5 | adc53b7163db0439c1a8163f084dbae32f784ec0 | CI success |
| marathon_ted_pipeline | #39 | 8470598876c7c0d4cf61e223548c9083330882f8 | CI success |
| medical-translation-bot | #14 | 3164cd2631bd7c42b61475c1d20f90960a134f9a | production-ci success |
| medical-translation-bot | #15 | 3ec15f58f8300ec7d02e34e80892eaf819b7d2cb | production-ci success |
| medical-translation-bot | #16 | 67624950d67b23958752b0a08e5a72bd63be8eff | production-ci success — **لا يشمل OCR runtime** |
| medical-translation-bot | #17 | 865ad9ec92894d69d4e2105dd9d3ae72420001be | production-ci success |
| omni-medical-dictionaries | #14 | 4faf0883db649a7c05909d9936d3fa49152c0606 | Python CI success |
| omni-medical-dictionaries | #15 | 8c7b16aa7d4e14c6e6a692c977f3194be12a91d9 | Python CI success |
| omni-medical-suite | #53 | 9b3c8ebf68e5ff90a6b0688f9da4d4d2352301ff | 11 workflow runs returned success |
| omnicat | #2 | 5a1810329513a82d95e4f97a07039f5eb3454802 | CI success |
| telegram-tools | #20 | e50ab172347cd24d7a313e5f7f6b5dd0800f0c76 | Python CI success |
| tg-campaign-toolkit | #20 | 7fe8dc8a59682c74e1fadba94d0a1158ed00b72b | R7 Registry + Safety tests success |
| tg-campaign-toolkit | #21 | a0f47b49e3ae6575824a2f874942dc7619f0cb40 | R7 Registry + Safety tests success |

**النتيجة المثبتة:** لكل PR من الأربعة عشر تشغيل PR واحد على الأقل على SHA الرأس المذكور أعاد completed/success؛ وفي omni-medical-suite#53 ظهرت 11 تشغيلات ناجحة. هذه تثبت نجاح workflows المنفذة، ولا تثبت تلقائيًا توافق كل استخدامات المكتبات أو صحة الوظائف السريرية.

أضيف إلى ذلك دمج repo-sync-toolkit#12 بصورة منفصلة؛ لذلك إجمالي الدمج المذكور في التقرير هو **15 PR** (14 عبر البوابة + #12)، وليس 14 فقط.

## 3. نتيجة حرجة: PaddleOCR 3.7 في medical-translation-bot#16

التغيير في PR #16 اقتصر على رفع الحد الأدنى:

paddleocr>=2.7.0 → paddleocr>=3.7.0

لكن ملف .github/workflows/ci-production.yml يستبعد صراحةً paddleocr وpaddlepaddle عند إنشاء ملف متطلبات CI:

    grep -vE '^(paddleocr|paddlepaddle)([<=>]|$)' requirements.txt > /tmp/requirements-ci.txt

ثم يشغّل pytest -q ويترجم ملفات Python. لذلك نجاح production-ci لا يثبت تثبيت PaddleOCR 3.7 أو تهيئة نموذج العربية أو إجراء inference فعلي.

فحص الكود الحالي أظهر:

- scripts/ocr_engine.py يهيئ PaddleOCR(lang="ar", use_textline_orientation=True).
- مسار predict() يقرأ rec_texts وrec_scores، وهو مسار واجهة 3.x.
- مسار ocr(path, cls=True) القديم لا ينبغي أن يُستخدم مع PaddleOCR 3.x؛ يُحتفظ به كتوافق رجعي لنسخ 2.x فقط.
- scripts/production_pipeline.py كان يصف النموذج دائمًا بأنه PP-OCRv5 Arabic / Tesseract fallback دون إثبات أن PP-OCRv5 هو النموذج الفعلي.
- مسار الصور لم يكن يرفق ocr_manifest، بخلاف مسار PDF، ما يؤدي إلى فقدان provenance وقد يسجل المحرك على أنه direct.

توثيق PaddleOCR 3.x يصف predict() وحقول rec_texts/rec_scores، ويبين أن cls=True لم يعد وسيطًا صالحًا في مسار 3.x:
- https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/OCR.html
- https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/update/upgrade_notes.en.md

**التصنيف:** CI لـPR #16 = PROVEN؛ اختبار OCR runtime الفعلي = UNPROVEN؛ صحة تسمية PP-OCRv5 القديمة = CONTRADICTED.

بدأ إصلاح محدود في medical-translation-bot#19 على فرع مستقل. يضيف اختبارات اصطناعية غير سريرية لتثبيت مسار 3.x وتسجيل provenance وإصلاح metadata لمسار الصور. PR ما زال Draft؛ ولا يدّعي أنه شغّل أوزان PaddleOCR الحقيقية أو نفذ OCR فعليًا.

## 4. ترقيات أخرى تحتاج تحقق توافق مستقل

نجاح CI وحده لا يحسم أثر الترقيات التالية، خصوصًا عندما يكون التغيير رئيسيًا أو يمس مسار ML/OCR:

| PR | التغيير | ما يلزم قبل اعتباره متحقق التوافق |
|---|---|---|
| marathon_ted_pipeline#5 | lxml 4.9 → 6.1 | اختبارات XML/HTML المستخدمة فعليًا |
| medical-translation-bot#15 | Pillow 10 → 13 | اختبارات فتح/تحويل/حفظ الصور المستخدمة |
| omni-medical-dictionaries#14 | transformers 4.x → 5.x | اختبار تحميل tokenizer/model وواجهات التدريب/الاستدلال |
| telegram-tools#20 | torch 2.2 → 2.14 | اختبار CPU/GPU، تحميل checkpoints، inference والتدريب |
| omni-medical-dictionaries#15 | pdf2image 1.16 → 1.17 | اختبار تحويل PDF متعدد الصفحات وPoppler |
| tg-campaign-toolkit#21 | PyMuPDF 2.1 → 2.2 | اختبار فتح/استخراج/ترميز PDF |
| medical-translation-bot#17 | OpenCV headless 5.0 → 5.1 | اختبار قراءة/تحويل الصور في مسارات OCR |

هذه ليست أحكامًا بأن الترقيات معطوبة؛ هي فجوات إثبات لم تُغلق بعد. الأولوية الأعلى هي ترقية PaddleOCR وTransformers وTorch لأنها تمس مباشرة مسارات OCR/ML.

## 5. تصحيح سياسة SumatraPDF

### ما تم التحقق منه

- GitHub API يعيد DrAbdulmalek/sumatrapdf بوصفه fork=false مع ترخيص GPL-3.0.
- الموقع الرسمي للمشروع يوجّه المطورين إلى المستودع الأصلي sumatrapdfreader/sumatrapdf، ويعرض المشروع تحت GPL-3.0.
- وجود repo_slug=DrAbdulmalek/sumatrapdf في خانة upstream لم يكن يحقق تحققًا مستقلًا من المصدر الأصلي.

المصدر الرسمي: https://www.sumatrapdfreader.org/docs/Contribute-to-SumatraPDF

### التعديل المقترح على الفرع الحالي

- فصل سجل upstream الرسمي sumatrapdfreader/sumatrapdf عن النسخة المحلية DrAbdulmalek/sumatrapdf.
- إبقاء النسخة المحلية استثناء CLI معزولًا صريحًا، لا تبعية مكتبية.
- تعديل license_audit.py لمطابقة استثناءات watchlist بواسطة owner/repo كاملًا بدل اسم المستودع وحده؛ المطابقة بالاسم المجرد قد تمنح مستودعًا مختلفًا استثناءً غير مقصود.
- إضافة اختبارات selftest لحالة تصادم أسماء المستودعات وللاستثناء المحلي المحدد بالـslug.

**تنبيه:** بعد هذا التعديل يجب إعادة تشغيل license_audit.py --selftest ثم التدقيق الحي على الحساب. لا أصف نتيجة التدقيق بعد التعديل بأنها PASS قبل تشغيلها.

## 6. مراجعة إغلاقات PR الخمس

تأكدت أن PRs الخمس أُغلقت وليست مدمجة. لكن أوصافها تظهر أن أربعًا منها تحتوي ملفات Harness متعددة ومكيّفة لكل مستودع (مثل AGENTS.md وملفات الحالة وبوابات التحقق)، بينما الخامسة تتعلق بمؤشر بيانات Google Drive.

وجود موضوع أو عنوان مشترك لا يثبت وحده أن التنفيذين متطابقان أو أن إحداهما تغطي الأخرى. التعليقات المنشورة تذكر مرجعًا موحدًا، لكن لا يوجد في تقرير الجولة جدول مقارنة ملف-بملف يثبت أن العمل الفريد قد نُقل أو لم يعد مطلوبًا.

**التصنيف:** إغلاق PRs مثبت؛ وصفها بأنها نسخ متطابقة تمامًا = PARTIALLY_PROVEN. لا أعيد فتحها آليًا في هذا التغيير؛ يلزم قرار مراجعة فردي بعد مقارنة محتواها بالمرجع وبالاحتياج الفعلي لكل مستودع.

## 7. تصحيح الإحصاءات

الأرقام المنشورة تحتاج تفسيرًا قبل اعتبارها reconciliation نهائيًا:

- الجرد الأولي: 197 PR مفتوحة و86 Draft.
- جدول المتبقي يسجل 80 Draft، أي فرق 6 دون بيان انتقال أو إعادة تصنيف.
- مجموع صفوف جدول المتبقي = 192، وليس 197. إذا كانت الفئات متداخلة فيجب التصريح بذلك؛ وإذا كانت متنافية فهناك 5 PR غير ممثلة.
- 14 دمجًا آليًا + دمج #12 المنفصل = 15 عملية دمج.
- لا يجوز استخدام عبارة 197/197 محسومة إلا مع manifest لكل PR يحدد آخر حالة وفعل وسبب، مع إزالة التكرار وتوضيح الفئات المتداخلة.

## 8. القرار التشغيلي

1. لا جولة دمج آلي جديدة حتى إعادة بناء manifest الـ197 PR والتحقق من العدّادات.
2. إبقاء medical-translation-bot#19 Draft حتى CI الأخضر ومراجعة الاختبارات؛ ثم إجراء smoke test حقيقي لـPaddleOCR 3.7 في بيئة معزولة ببيانات اصطناعية فقط.
3. مراجعة ترقيات Transformers وTorch وPillow وlxml وPyMuPDF وOpenCV باختبارات توافق مناسبة قبل إعلانها متحققة.
4. تشغيل تدقيق التراخيص بعد إصلاح المطابقة بالـslug والتحقق من المصدر الأصلي.
5. عدم دمج هذا التقرير أو أي PR مراجعة تلقائيًا؛ جميع التغييرات المقترحة تبقى في فروع وPRs مستقلة.

## 9. حدود هذا التقرير

لم يتم تشغيل التطبيق على جهاز المستخدم، ولم تُستخدم ملفات مرضى أو بيانات سريرية، ولم تُنزّل أوزان OCR، ولم تُنفذ اختبارات inference فعلية. سجلات GitHub Actions وبيانات PR هي دليل على ما شُغّل في CI فقط.
