from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sys


@dataclass
class ExcludedRepoDetail:
    name: str
    path: str
    current_branch: str | None
    reasons: list[str]
    details: dict[str, object]


@dataclass
class ExcludedReposSummary:
    generated_at: str
    audit_file: str
    clean_list_file: str
    total_audited: int
    total_clean: int
    total_excluded: int
    reason_counts: dict[str, int]
    excluded_repos: list[ExcludedRepoDetail]


def analyze_exclusion_reasons(entry: dict[str, object]) -> tuple[list[str], dict[str, object]]:
    reasons: list[str] = []
    details: dict[str, object] = {}

    error_val = entry.get("error")
    if error_val:
        reasons.append("audit_error")
        details["error"] = error_val

    is_git = bool(entry.get("is_git_repo", True))
    if not is_git:
        reasons.append("not_git_repo")

    if bool(entry.get("unborn_head", False)):
        reasons.append("unborn_head")

    dirty_count = int(entry.get("dirty_count") or 0)
    if dirty_count > 0:
        reasons.append("dirty_working_tree")
        details["dirty_count"] = dirty_count
        if entry.get("dirty_samples"):
            details["dirty_samples"] = entry.get("dirty_samples")

    large_files = entry.get("large_files")
    if isinstance(large_files, list) and len(large_files) > 0:
        reasons.append("large_files")
        details["large_files_count"] = len(large_files)
        details["large_files"] = large_files

    unwanted_items = entry.get("unwanted_items")
    if isinstance(unwanted_items, list) and len(unwanted_items) > 0:
        reasons.append("unwanted_items")
        details["unwanted_items_count"] = len(unwanted_items)
        details["unwanted_items"] = unwanted_items

    if not reasons:
        reasons.append("not_in_clean_list_unspecified")

    return reasons, details


def build_excluded_report(
    audit_path: Path,
    clean_list_path: Path,
    json_out: Path,
    md_out: Path,
) -> ExcludedReposSummary:
    if not audit_path.exists():
        raise FileNotFoundError(f"ملف تقرير التدقيق غير موجود: {audit_path}")

    raw_data = json.loads(audit_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list):
        raise ValueError("بنية /tmp/repos_audit.json المتوقعة هي قائمة (list) من المستودعات.")

    clean_names: set[str] = set()
    if clean_list_path.exists():
        clean_names = {
            line.strip()
            for line in clean_list_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }

    excluded_list: list[ExcludedRepoDetail] = []
    reason_counts: dict[str, int] = {}

    for item in raw_data:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or Path(str(item.get("path", "unknown"))).name)
        if name in clean_names:
            continue

        reasons, details = analyze_exclusion_reasons(item)
        for r in reasons:
            reason_counts[r] = reason_counts.get(r, 0) + 1

        branch_val = item.get("current_branch")
        excluded_list.append(
            ExcludedRepoDetail(
                name=name,
                path=str(item.get("path", "")),
                current_branch=str(branch_val) if branch_val is not None else None,
                reasons=reasons,
                details=details,
            )
        )

    excluded_list.sort(key=lambda x: x.name.lower())

    summary = ExcludedReposSummary(
        generated_at=datetime.now(timezone.utc).isoformat(),
        audit_file=str(audit_path.resolve()),
        clean_list_file=str(clean_list_path.resolve()),
        total_audited=len(raw_data),
        total_clean=len(clean_names),
        total_excluded=len(excluded_list),
        reason_counts=dict(sorted(reason_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        excluded_repos=excluded_list,
    )

    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(
        json.dumps(asdict(summary), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_lines: list[str] = [
        "# تقرير المستودعات المستبعدة من قائمة النظيفة",
        "",
        f"- **تاريخ التوليد (UTC):** `{summary.generated_at}`",
        f"- **إجمالي العناصر المدققة:** `{summary.total_audited}`",
        f"- **عدد المستودعات النظيفة:** `{summary.total_clean}`",
        f"- **عدد المستودعات المستبعدة:** `{summary.total_excluded}`",
        "",
        "## توزيع أسباب الاستبعاد",
        "",
    ]

    if summary.reason_counts:
        for reason, cnt in summary.reason_counts.items():
            md_lines.append(f"- `{reason}`: {cnt}")
    else:
        md_lines.append("- لا توجد أسباب استبعاد مسجلة.")

    md_lines.extend(["", "## تفاصيل المستودعات المستبعدة", ""])

    if not excluded_list:
        md_lines.append("جميع المستودعات المدققة مدرجة في قائمة النظيفة.")
    else:
        for repo in excluded_list:
            branch_display = repo.current_branch or "غير متاح"
            md_lines.append(f"### `{repo.name}`")
            md_lines.append(f"- **المسار:** `{repo.path}`")
            md_lines.append(f"- **الفرع الحالي:** `{branch_display}`")
            md_lines.append(f"- **الأسباب:** {', '.join(f'`{r}`' for r in repo.reasons)}")
            if repo.details:
                md_lines.append(
                    f"- **تفاصيل إضافية:** `{json.dumps(repo.details, ensure_ascii=False)}`"
                )
            md_lines.append("")

    md_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.write_text("\n".join(md_lines), encoding="utf-8")

    return summary


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="توليد تقرير مفصل بالمستودعات المستبعدة من قائمة النظيفة وأسباب استبعاد كل منها."
    )
    parser.add_argument(
        "--audit-json",
        type=Path,
        default=Path("/tmp/repos_audit.json"),
        help="مسار ملف تقرير التدقيق JSON (الافتراضي: /tmp/repos_audit.json).",
    )
    parser.add_argument(
        "--clean-list",
        type=Path,
        default=Path("/tmp/clean_repos.txt"),
        help="مسار ملف قائمة المستودعات النظيفة (الافتراضي: /tmp/clean_repos.txt).",
    )
    parser.add_argument(
        "--out-json",
        type=Path,
        default=Path("/tmp/excluded_repos_report.json"),
        help="مسار حفظ التقرير بصيغة JSON.",
    )
    parser.add_argument(
        "--out-md",
        type=Path,
        default=Path("/tmp/excluded_repos_report.md"),
        help="مسار حفظ التقرير بصيغة Markdown.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        summary = build_excluded_report(
            audit_path=args.audit_json,
            clean_list_path=args.clean_list,
            json_out=args.out_json,
            md_out=args.out_md,
        )
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"خطأ في توليد التقرير: {exc}", file=sys.stderr)
        return 1

    print("=== ملخص المستودعات المستبعدة ===")
    print(f"إجمالي المدقق  : {summary.total_audited}")
    print(f"النظيفة        : {summary.total_clean}")
    print(f"المستبعدة      : {summary.total_excluded}")
    print(f"تقرير JSON     : {args.out_json.resolve()}")
    print(f"تقرير Markdown : {args.out_md.resolve()}")
    if summary.reason_counts:
        print("أسباب الاستبعاد:")
        for reason, cnt in summary.reason_counts.items():
            print(f"  - {reason}: {cnt}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
