
def _prefer_existing_over_candidate(existing_path: str, candidate_path: str) -> bool:
    """
    يعيد True إذا كان يجب الإبقاء على existing_path وعزل candidate_path،
    أو False إذا كان candidate_path أولى بالإبقاء (مثلاً غير مرقّم مقابل مرقّم).
    """
    existing_name = Path(existing_path).name
    candidate_name = Path(candidate_path).name
    existing_is_numbered = normalize_numbered_name(existing_name) is not None
    candidate_is_numbered = normalize_numbered_name(candidate_name) is not None

    if existing_is_numbered and not candidate_is_numbered:
        return False
    return True


def find_duplicate_downloads(
    downloads_dir: Path,
    github_root: Path,
    quarantine_dir: Path,
    include_subdirs: bool = False,
) -> list[DuplicateCandidate]:
    repo_hashes = index_repo_hashes(github_root)
    # يخزّن لكل بصمة المسار المُفضَّل الإبقاء عليه داخل ~/Downloads
    preferred_download_by_hash: dict[str, str] = {}
    candidates: list[DuplicateCandidate] = []

    iterator = downloads_dir.rglob("*") if include_subdirs else downloads_dir.iterdir()
    files = sorted(
        (p for p in iterator if p.is_file() and not p.is_symlink()),
        key=lambda p: (normalize_numbered_name(p.name) is not None, p.name.lower()),
    )

    for item in files:
        if any(part in IGNORED_DIRS for part in item.parts):
            continue

        digest = sha256_file(item)
        if not digest:
            continue

        size_bytes = item.stat().st_size
        rel_name = item.relative_to(downloads_dir).as_posix()
        q_target = str(quarantine_dir / rel_name)

        # 1. الأولوية المطلقة لنسخة المستودع عند تطابق البصمة
        if digest in repo_hashes:
            candidates.append(
                DuplicateCandidate(
                    source_path=str(item),
                    matched_against=repo_hashes[digest][0],
                    reason="identical_to_repo_file",
                    quarantine_target=q_target,
                    size_bytes=size_bytes,
                )
            )
            continue

        # 2. إذا كان الملف مرقّماً وله أصل غير مرقّم في المجلد نفسه بنفس البصمة، نعزل المرقّم
        base_name = normalize_numbered_name(item.name)
        if base_name:
            base_peer = item.parent / base_name
            if base_peer.is_file() and sha256_file(base_peer) == digest:
                candidates.append(
                    DuplicateCandidate(
                        source_path=str(item),
                        matched_against=str(base_peer),
                        reason="numbered_duplicate_in_downloads",
                        quarantine_target=q_target,
                        size_bytes=size_bytes,
                    )
                )
                continue

        # 3. مقارنة مع ملف سابق بنفس البصمة مع تفضيل غير المرقّم
        if digest in preferred_download_by_hash:
            keeper = preferred_download_by_hash[digest]
            if _prefer_existing_over_candidate(keeper, str(item)):
                candidates.append(
                    DuplicateCandidate(
                        source_path=str(item),
                        matched_against=keeper,
                        reason="duplicate_within_downloads",
                        quarantine_target=q_target,
                        size_bytes=size_bytes,
                    )
                )
            else:
                keeper_path = Path(keeper)
                keeper_rel = keeper_path.relative_to(downloads_dir).as_posix()
                candidates.append(
                    DuplicateCandidate(
                        source_path=keeper,
                        matched_against=str(item),
                        reason="duplicate_within_downloads",
                        quarantine_target=str(quarantine_dir / keeper_rel),
                        size_bytes=keeper_path.stat().st_size,
                    )
                )
                preferred_download_by_hash[digest] = str(item)
            continue

        preferred_download_by_hash[digest] = str(item)

    return candidates

