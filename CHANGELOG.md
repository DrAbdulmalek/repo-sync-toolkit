# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased] — مدقق اتفاقيات المحفظة (2026-12-01)

### أُضيف
- **`conventions_checker.py`**: تدقيق اتفاقيات التطوير على محفظة المستودعات
  (tests، CHANGELOG بنمط Keep a Changelog، CI، تزامن الإصدار
  `setup.py/pyproject` مقابل `__version__`، SECURITY، بوابة أسرار) —
  الوضع المحلي عبر `config/repos.txt` والوضع البعيد عبر GitHub API.
  الأنماط المفحوصة مستمدة من اتفاقيات telegram-tools المطبّقة عبر
  PRs #22/#23/#24 (حيث أصلح انحراف إصدار تكرر مرتين: 1.2.1 بعد 1.4.0
  ثم بعد 1.5.0).
- **`tests/test_conventions_checker.py`**: 7 اختبارات offline (شجرات وهمية)
  تشمل كشف انحراف الإصدار وغياب الاختبارات/السجل.
- **`.github/workflows/conventions.yml`**: CI للاختبارات (3.12).
- **`CHANGELOG.md`**: هذا الملف نفسه — المستودع لم يكن يستوفي الفحص الذي
  يفرضه على غيره (يُضاف أولاً ليكون قدوة).
- **`docs/CONVENTIONS_RUNBOOK.md`**: المنهجية وخرائط الفحوص والمصدر.
