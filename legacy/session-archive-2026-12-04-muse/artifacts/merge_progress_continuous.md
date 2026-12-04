# تقدم الدمج المتواصل — My Passport

**الخطة:** alphacode-continuous-plan.md · **البدء:** 2026-12-04
**القاعدة:** القرص هو الحكم. لا حذف. التكرار → _Merge_Duplicates/، التعارض → النسختان.

## المرحلة A — دمج sorted2

| المجلد | فريدة | تكرار | تعارض | أخطاء | التقرير (EXEC) | ملاحظة |
|--------|-------|-------|--------|-------|----------------|--------|
| الرضوان | 31 | 22 | 0 | 0 | merge_log_20261204_030654_EXEC | منفَّذ قبل الخطة (تحقّق: sorted2=0) |
| al-quran al-kareem | 15 | 0 | 0 | 0 | merge_log_20261204_104418_EXEC | نظيف |
| aurdino | 7 | 0 | 0 | 0 | merge_log_20261204_104444_EXEC | نظيف |
| english learning | 1 | 0 | 0 | 0 | merge_log_20261204_104505_EXEC | نظيف |
| dictdata | 66 | 1 | 0 | 0 | merge_log_20261204_104530_EXEC | 1 تكرار في _Merge_Duplicates |
| open_source apps | 71 | 4 | 0 | 0 | merge_log_20261204_105052_EXEC | 4 تكرار |
| programmimg | 175 | 7 | 0 | 0 | merge_log_20261204_105120_EXEC | 7 تكرار |
| حسابات ابن النفيس | 5 | 0 | 0 | 0 | merge_log_20261204_105141_EXEC | نظيف |
| رابطة تنظير المفاصل | 6 | 0 | 0 | 0 | merge_log_20261204_105202_EXEC | نظيف |
| روابط مهمة | 4 | 0 | 0 | 0 | merge_log_20261204_105223_EXEC | نظيف |
| مركز العلاج الفيزيائي | 6 | 1 | 0 | 0 | merge_log_20261204_105245_EXEC | 1 تكرار |
| معادن | 9 | 0 | 0 | 0 | merge_log_20261204_105306_EXEC | نظيف |
| ملفات ترجمة متنوعة | 5 | 2 | 0 | 0 | merge_log_20261204_105334_EXEC | 2 تكرار |
| منوعات | 9 | 0 | 0 | 0 | merge_log_20261204_105357_EXEC | نظيف (dest=11: كان به 2) |
| translation files | 896 | 3 | 1 | 0 | merge_log_20261204_124129_EXEC | tree preserved; 3 dup + 1 conflict kept |
| كتب مصورة ومشروع ocr | 1261 | 183 | 4 | 0 | merge_log_20261204_125219_EXEC | 3 conflicts generated (frdat/aux) kept |
