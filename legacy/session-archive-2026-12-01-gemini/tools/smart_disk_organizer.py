#!/usr/bin/env python3
"""
Smart Disk Analyzer & Adaptive Organizer with Intelli File Manager Feedback Loop.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
from typing import Any


DEFAULT_CATEGORIES: dict[str, set[str]] = {
    "Documents_PDF_Books": {".pdf", ".epub", ".djvu", ".mobi", ".fb2"},
    "Documents_Office": {".doc", ".docx", ".xls", ".xlsx", ".csv", ".ppt", ".pptx", ".odt", ".ods", ".txt", ".md"},
    "Code_Dev": {".py", ".js", ".ts", ".jsx", ".tsx", ".c", ".cpp", ".h", ".hpp", ".cs", ".java", ".go", ".rs", ".sh", ".json", ".yaml", ".yml", ".toml", ".sql"},
    "Images": {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".svg", ".heic", ".tif", ".tiff", ".raw", ".dng"},
    "Audio": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".wma", ".opus"},
    "Video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".flv", ".m4v"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".zst", ".iso"},
    "Installers_Binaries": {".exe", ".msi", ".deb", ".rpm", ".AppImage", ".apk", ".dmg", ".bin"},
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_sha256(file_path: Path, chunk_size: int = 1024 * 1024) -> str | None:
    try:
        h = hashlib.sha256()
        with file_path.open("rb") as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def load_json_safe(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def import_intelli_rules(intelli_dir: Path | None) -> list[dict[str, Any]]:
    """
    يحاول قراءة قواعد موجودة داخل مجلد مشروع Intelli File Manager إن وُجدت،
    ويدعم صيغ JSON الشائعة (قائمة قواعد أو قاموس يحتوي على rules).
    """
    imported: list[dict[str, Any]] = []
    if not intelli_dir or not intelli_dir.exists():
        return imported

    candidates = [
        intelli_dir / "rules.json",
        intelli_dir / "intelli_rules.json",
        intelli_dir / "config" / "rules.json",
    ]
    for cand in candidates:
        data = load_json_safe(cand, None)
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    imported.append(item)
        elif isinstance(data, dict) and isinstance(data.get("rules"), list):
            for item in data["rules"]:
                if isinstance(item, dict):
                    imported.append(item)
    return imported


def load_state(state_dir: Path, intelli_dir: Path | None) -> dict[str, Any]:
    learned_path = state_dir / "learned_rules.json"
    default_state = {
        "version": 1,
        "updated_at": utc_now_iso(),
        "learned_rules": [],  # [{"type": "ext"|"regex"|"keyword", "pattern": ..., "category": ..., "weight": ...}]
        "imported_intelli_rules": import_intelli_rules(intelli_dir),
    }
    state = load_json_safe(learned_path, default_state)
    state.setdefault("learned_rules", [])
    fresh_imported = import_intelli_rules(intelli_dir)
    if fresh_imported:
        state["imported_intelli_rules"] = fresh_imported
    return state


def infer_base_category(ext: str, rel_parts: tuple[str, ...], name_lower: str) -> tuple[str, float, str]:
    # 1. استنتاج دلالي من المسار/الاسم أولاً
    path_text = " ".join(rel_parts).lower() + " " + name_lower
    if any(k in path_text for k in ("orthop", "ortho", "arthro", "fracture", "dicom", "medical", "anatomy", "عظام", "طب")):
        if ext in {".pdf", ".epub", ".djvu", ".doc", ".docx", ".txt", ".md"}:
            return "Medical_Orthopedics_Docs", 0.86, "semantic_keyword+doc"

    # 2. قواعد الامتدادات الافتراضية المستوحاة من Intelli File Manager
    for category, exts in DEFAULT_CATEGORIES.items():
        if ext in exts:
            return category, 0.82, f"default_ext:{ext}"

    return "Unsorted_Review", 0.30, f"unknown_ext:{ext or 'none'}"


def match_custom_rules(
    rules: list[dict[str, Any]],
    file_path: Path,
    rel_path: str,
    ext: str,
) -> tuple[str, float, str] | None:
    name_lower = file_path.name.lower()
    rel_lower = rel_path.lower()

    for rule in reversed(rules):  # الأحدث أولوية أعلى
        rtype = str(rule.get("type", "")).strip()
        pattern = str(rule.get("pattern", "")).strip()
        category = str(rule.get("category", "")).strip()
        weight = float(rule.get("weight", 0.95))
        if not pattern or not category:
            continue

        if rtype == "ext" and ext == (pattern if pattern.startswith(".") else f".{pattern.lower()}"):
            return category, min(0.99, weight), f"rule:ext:{pattern}"
        if rtype == "keyword" and (pattern.lower() in name_lower or pattern.lower() in rel_lower):
            return category, min(0.99, weight), f"rule:keyword:{pattern}"
        if rtype == "regex":
            try:
                if re.search(pattern, rel_path, flags=re.IGNORECASE):
                    return category, min(0.99, weight), f"rule:regex:{pattern}"
            except re.error:
                continue
    return None


def scan_and_plan(
    source_dir: Path,
    target_dir: Path,
    state: dict[str, Any],
    min_confidence: float = 0.75,
    hash_files: bool = True,
) -> dict[str, Any]:
    all_rules: list[dict[str, Any]] = list(state.get("imported_intelli_rules", [])) + list(state.get("learned_rules", []))
    entries: list[dict[str, Any]] = []
    hash_to_paths: dict[str, list[str]] = defaultdict(list)
    ext_counter: Counter[str] = Counter()
    category_counter: Counter[str] = Counter()
    total_size = 0

    for p in sorted(source_dir.rglob("*")):
        if not p.is_file() or p.is_symlink():
            continue
        # تجنب إعادة فحص مجلد الوجهة إذا كان داخل المصدر
        try:
            p.relative_to(target_dir)
            continue
        except ValueError:
            pass

        try:
            st = p.stat()
        except OSError:
            continue

        rel_path = str(p.relative_to(source_dir))
        ext = p.suffix.lower()
        size = int(st.st_size)
        total_size += size
        ext_counter[ext or "<no_ext>"] += 1

        digest = compute_sha256(p) if hash_files else None
        if digest:
            hash_to_paths[digest].append(rel_path)

        custom_hit = match_custom_rules(all_rules, p, rel_path, ext)
        if custom_hit:
            category, conf, reason = custom_hit
        else:
            category, conf, reason = infer_base_category(ext, p.parts, p.name.lower())

        category_counter[category] += 1
        suggested_dest = str(target_dir / category / p.name)
        needs_review = conf < min_confidence or category == "Unsorted_Review"

        entries.append(
            {
                "source_path": str(p),
                "rel_path": rel_path,
                "name": p.name,
                "ext": ext,
                "size_bytes": size,
                "sha256": digest,
                "category": category,
                "suggested_dest": suggested_dest,
                "confidence": round(conf, 3),
                "reason": reason,
                "needs_review": needs_review,
                "is_duplicate": False,
            }
        )

    duplicates: dict[str, list[str]] = {}
    for digest, paths in hash_to_paths.items():
        if len(paths) > 1:
            duplicates[digest] = paths

    dup_set = {path for paths in duplicates.values() for path in paths[1:]}
    for item in entries:
        if item["rel_path"] in dup_set:
            item["is_duplicate"] = True

    insights = {
        "generated_at": utc_now_iso(),
        "source_dir": str(source_dir),
        "target_dir": str(target_dir),
        "total_files": len(entries),
        "total_size_bytes": total_size,
        "top_extensions": ext_counter.most_common(15),
        "category_distribution": dict(category_counter),
        "duplicate_groups_count": len(duplicates),
        "duplicate_extra_files_count": len(dup_set),
        "needs_review_count": sum(1 for e in entries if e["needs_review"]),
    }

    return {
        "insights": insights,
        "duplicates": duplicates,
        "entries": entries,
    }


def safe_move(src: Path, dst: Path) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    final_dst = dst
    if final_dst.exists():
        stem = dst.stem
        suffix = dst.suffix
        idx = 1
        while True:
            cand = dst.with_name(f"{stem}__dup{idx}{suffix}")
            if not cand.exists():
                final_dst = cand
                break
            idx += 1
    shutil.move(str(src), str(final_dst))
    return final_dst


def interactive_apply_and_learn(
    plan: dict[str, Any],
    state: dict[str, Any],
    state_dir: Path,
    intelli_dir: Path | None,
    auto_move_confident: bool = False,
) -> None:
    target_dir = Path(plan["insights"]["target_dir"])
    feedback_log_path = state_dir / "user_choices.jsonl"
    learned_rules: list[dict[str, Any]] = state.setdefault("learned_rules", [])

    for item in plan["entries"]:
        src = Path(item["source_path"])
        if not src.exists():
            continue

        chosen_category = item["category"]
        chosen_action = "move"

        if item["needs_review"] or not auto_move_confident:
            print("\n--------------------------------------------------")
            print(f"الملف: {item['rel_path']} ({item['size_bytes']} bytes) | مكرر: {item['is_duplicate']}")
            print(f"التصنيف المقترح: {item['category']} (ثقة: {item['confidence']} | السبب: {item['reason']})")
            print("خياراتك: [y] اعتماد المقترح  |  [c] تصنيف/مجلد مخصص  |  [s] تخطي  |  [q] إنهاء")
            choice = input("اختيارك: ").strip().lower()

            if choice == "q":
                print("تم إيقاف الجلسة وحفظ ما تم تعلمه.")
                break
            elif choice == "s":
                chosen_action = "skip"
            elif choice == "c":
                new_cat = input("أدخل اسم الفئة/المجلد: ").strip()
                if not new_cat:
                    chosen_action = "skip"
                else:
                    chosen_category = new_cat
                    rule_type = input("تعميم قاعدة؟ [ext / keyword / none]: ").strip().lower()
                    if rule_type == "ext" and item["ext"]:
                        learned_rules.append({"type": "ext", "pattern": item["ext"], "category": new_cat, "weight": 0.95})
                    elif rule_type == "keyword":
                        kw = input("أدخل الكلمة المفتاحية: ").strip()
                        if kw:
                            learned_rules.append({"type": "keyword", "pattern": kw, "category": new_cat, "weight": 0.92})
            elif choice in ("", "y"):
                # تعزيز قاعدة إذا كان التصنيف ناتجاً عن استنتاج أولي وأكده المستخدم
                if item["category"] != "Unsorted_Review" and item["ext"]:
                    learned_rules.append({"type": "ext", "pattern": item["ext"], "category": item["category"], "weight": 0.90})
            else:
                chosen_action = "skip"

        moved_to: str | None = None
        if chosen_action == "move":
            dest_path = target_dir / chosen_category / src.name
            actual_dest = safe_move(src, dest_path)
            moved_to = str(actual_dest)

        choice_record = {
            "timestamp": utc_now_iso(),
            "rel_path": item["rel_path"],
            "ext": item["ext"],
            "size_bytes": item["size_bytes"],
            "sha256": item["sha256"],
            "suggested_category": item["category"],
            "chosen_action": chosen_action,
            "chosen_category": chosen_category,
            "moved_to": moved_to,
        }
        append_jsonl(feedback_log_path, choice_record)

        # تغذية مجلد مشروع Intelli File Manager بملف اختيارات المستخدم إن وُجد
        if intelli_dir and intelli_dir.exists():
            append_jsonl(intelli_dir / "feedback_choices.jsonl", choice_record)

    state["updated_at"] = utc_now_iso()
    save_json_atomic(state_dir / "learned_rules.json", state)

    # تصدير حزمة القواعد المحدثة إلى Intelli File Manager إن وُجد
    if intelli_dir and intelli_dir.exists():
        save_json_atomic(
            intelli_dir / "learned_rules_from_analyzer.json",
            {
                "exported_at": utc_now_iso(),
                "learned_rules": state["learned_rules"],
            },
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Smart disk file analyzer and adaptive organizer.")
    parser.add_argument("--source", required=True, type=Path, help="المجلد أو القرص المراد تحليله وفرزه")
    parser.add_argument("--target", required=True, type=Path, help="مجلد الوجهة المنظم للفرز")
    parser.add_argument("--state-dir", default=Path.home() / ".config" / "smart-disk-organizer", type=Path, help="مجلد حفظ القواعد والسجلات")
    parser.add_argument("--intelli-dir", default=None, type=Path, help="مسار مشروع Intelli File Manager لتبادل القواعد والاستنتاجات")
    parser.add_argument("--min-confidence", default=0.75, type=float, help="حد الثقة الأدنى قبل طلب مراجعة المستخدم")
    parser.add_argument("--no-hash", action="store_true", help="تعطيل حساب SHA-256 لتسريع الفحص على الأقراص الضخمة جداً")
    parser.add_argument("--mode", choices=["analyze", "apply"], default="analyze", help="analyze للمعاينة والتقارير، أو apply للتنفيذ والتعلم التفاعلي")
    parser.add_argument("--auto-move-confident", action="store_true", help="نقل الملفات عالية الثقة تلقائياً أثناء apply والسؤال فقط عن غير المؤكدة")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    source_dir = args.source.resolve()
    target_dir = args.target.resolve()
    state_dir = args.state_dir.resolve()
    intelli_dir = args.intelli_dir.resolve() if args.intelli_dir else None

    if not source_dir.exists() or not source_dir.is_dir():
        print(f"المسار المصدر غير موجود أو ليس مجلداً: {source_dir}")
        return 1

    state = load_state(state_dir, intelli_dir)
    plan = scan_and_plan(
        source_dir=source_dir,
        target_dir=target_dir,
        state=state,
        min_confidence=args.min_confidence,
        hash_files=not args.no_hash,
    )

    save_json_atomic(state_dir / "latest_plan.json", plan)
    save_json_atomic(state_dir / "analysis_insights.json", plan["insights"])

    if intelli_dir and intelli_dir.exists():
        save_json_atomic(intelli_dir / "latest_disk_insights.json", plan["insights"])
        save_json_atomic(intelli_dir / "latest_sort_plan.json", plan)

    print("=== ملخص تحليل القرص ===")
    print(json.dumps(plan["insights"], ensure_ascii=False, indent=2))

    if args.mode == "apply":
        interactive_apply_and_learn(
            plan=plan,
            state=state,
            state_dir=state_dir,
            intelli_dir=intelli_dir,
            auto_move_confident=args.auto_move_confident,
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
