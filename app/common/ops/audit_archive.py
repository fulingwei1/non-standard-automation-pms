# -*- coding: utf-8 -*-
"""审计日志不可变归档与链式哈希验真。"""

from __future__ import annotations

import gzip
import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.common.ops.hashing import (
    GENESIS_HASH,
    canonical_json,
    chain_hash,
    read_json,
    sha256_file,
    write_json,
)


@dataclass
class ArchiveManifest:
    created_at: str
    source_tables: List[str]
    start: str
    end: str
    record_count: int
    payload_file: str
    payload_sha256: str
    genesis_hash: str
    tip_hash: str
    purged: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ArchiveResult:
    ok: bool
    archive_dir: str
    status: str
    manifest: Optional[Dict[str, Any]] = None
    message: str = ""
    purged_counts: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _parse_day(value: str, *, end_of_day: bool = False) -> datetime:
    if "T" in value or " " in value:
        return datetime.fromisoformat(value.replace(" ", "T"))
    d = date.fromisoformat(value)
    return datetime.combine(d, time(23, 59, 59) if end_of_day else time.min)


def resolve_time_window(
    *,
    start: Optional[str] = None,
    end: Optional[str] = None,
    year_month: Optional[str] = None,
) -> Tuple[datetime, datetime]:
    if year_month:
        year, month = year_month.split("-", 1)
        from app.common.date_range import get_month_range_by_ym

        month_start, month_end = get_month_range_by_ym(int(year), int(month))
        return datetime.combine(month_start, time.min), datetime.combine(
            month_end, time(23, 59, 59)
        )
    if not start or not end:
        raise ValueError("必须提供 --month YYYY-MM，或同时提供 --start 与 --end")
    return _parse_day(start), _parse_day(end, end_of_day=True)


def _row_to_record(source: str, row: Any) -> Dict[str, Any]:
    data = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    data["_source"] = source
    return data


def collect_audit_records(
    db: Session,
    start: datetime,
    end: datetime,
) -> List[Dict[str, Any]]:
    """汇总系统级审计相关表（权限审计 + 登录尝试）。"""
    records: List[Dict[str, Any]] = []

    try:
        from app.models.user import PermissionAudit

        rows = (
            db.query(PermissionAudit)
            .filter(
                PermissionAudit.created_at >= start,
                PermissionAudit.created_at <= end,
            )
            .order_by(PermissionAudit.id.asc())
            .all()
        )
        for row in rows:
            records.append(_row_to_record("permission_audits", row))
    except Exception:
        pass

    try:
        from app.models.login_attempt import LoginAttempt

        rows = (
            db.query(LoginAttempt)
            .filter(
                LoginAttempt.created_at >= start,
                LoginAttempt.created_at <= end,
            )
            .order_by(LoginAttempt.id.asc())
            .all()
        )
        for row in rows:
            records.append(_row_to_record("login_attempts", row))
    except Exception:
        pass

    records.sort(
        key=lambda r: (
            str(r.get("created_at") or ""),
            str(r.get("_source") or ""),
            int(r.get("id") or 0),
        )
    )
    return records


def write_hash_chained_jsonl(
    records: Iterable[Dict[str, Any]],
    payload_path: Path,
) -> Tuple[int, str, str]:
    """写入 JSONL.gz，每行含 record + chain_hash；返回 (count, tip_hash, genesis)。"""
    prev = GENESIS_HASH
    count = 0
    payload_path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(payload_path, "wt", encoding="utf-8") as fh:
        for record in records:
            body = canonical_json(record)
            digest = chain_hash(prev, body)
            line = {"record": record, "prev_hash": prev, "chain_hash": digest}
            fh.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
            prev = digest
            count += 1
    return count, prev, GENESIS_HASH


def verify_audit_archive(archive_dir: Path | str) -> ArchiveResult:
    """独立验真：payload SHA-256 + 链式哈希。任一字节篡改 → TAMPERED。"""
    path = Path(archive_dir)
    manifest_path = path / "archive_manifest.json"
    if not manifest_path.exists():
        return ArchiveResult(
            ok=False,
            archive_dir=str(path),
            status="MISSING_MANIFEST",
            message="缺少 archive_manifest.json",
        )
    manifest = read_json(manifest_path)
    payload = path / manifest["payload_file"]
    if not payload.exists():
        return ArchiveResult(
            ok=False,
            archive_dir=str(path),
            status="MISSING_PAYLOAD",
            message="缺少归档 payload",
            manifest=manifest,
        )

    actual_sha = sha256_file(payload)
    if actual_sha != str(manifest.get("payload_sha256") or "").lower():
        return ArchiveResult(
            ok=False,
            archive_dir=str(path),
            status="TAMPERED",
            message="payload SHA-256 与清单不符",
            manifest=manifest,
        )

    prev = str(manifest.get("genesis_hash") or GENESIS_HASH)
    count = 0
    tip = prev
    import gzip as _gzip

    with _gzip.open(payload, "rt", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            obj = json.loads(line)
            record = obj.get("record")
            body = canonical_json(record)
            expected = chain_hash(prev, body)
            if obj.get("prev_hash") != prev or obj.get("chain_hash") != expected:
                return ArchiveResult(
                    ok=False,
                    archive_dir=str(path),
                    status="TAMPERED",
                    message=f"链式哈希在第 {count + 1} 条记录处断裂",
                    manifest=manifest,
                )
            prev = expected
            tip = expected
            count += 1

    if count != int(manifest.get("record_count") or -1):
        return ArchiveResult(
            ok=False,
            archive_dir=str(path),
            status="TAMPERED",
            message="记录数与清单不符",
            manifest=manifest,
        )
    if tip != str(manifest.get("tip_hash") or ""):
        return ArchiveResult(
            ok=False,
            archive_dir=str(path),
            status="TAMPERED",
            message="tip_hash 与清单不符",
            manifest=manifest,
        )

    return ArchiveResult(
        ok=True,
        archive_dir=str(path),
        status="VALID",
        message="验真通过",
        manifest=manifest,
    )


def _purge_archived(
    db: Session,
    start: datetime,
    end: datetime,
) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    from app.models.user import PermissionAudit
    from app.models.login_attempt import LoginAttempt

    q1 = db.query(PermissionAudit).filter(
        PermissionAudit.created_at >= start,
        PermissionAudit.created_at <= end,
    )
    counts["permission_audits"] = q1.count()
    q1.delete(synchronize_session=False)

    q2 = db.query(LoginAttempt).filter(
        LoginAttempt.created_at >= start,
        LoginAttempt.created_at <= end,
    )
    counts["login_attempts"] = q2.count()
    q2.delete(synchronize_session=False)
    db.commit()
    return counts


def archive_audit_logs(
    db: Session,
    *,
    output_root: Path | str = "data/audit_archives",
    start: Optional[str] = None,
    end: Optional[str] = None,
    year_month: Optional[str] = None,
    purge_archived: bool = False,
    confirm_purge: bool = False,
) -> ArchiveResult:
    """只读导出审计日志为 JSONL.gz + 链式哈希清单；默认不删线上数据。"""
    window_start, window_end = resolve_time_window(
        start=start, end=end, year_month=year_month
    )
    records = collect_audit_records(db, window_start, window_end)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    label = year_month or f"{window_start.date()}_{window_end.date()}"
    archive_dir = Path(output_root) / f"audit_{label}_{stamp}"
    archive_dir.mkdir(parents=True, exist_ok=False)
    payload_name = "audit_records.jsonl.gz"
    payload_path = archive_dir / payload_name

    count, tip_hash, genesis = write_hash_chained_jsonl(records, payload_path)
    payload_sha = sha256_file(payload_path)
    sources = sorted({r.get("_source") for r in records if r.get("_source")})
    manifest = ArchiveManifest(
        created_at=datetime.now().isoformat(timespec="seconds"),
        source_tables=sources,
        start=window_start.isoformat(timespec="seconds"),
        end=window_end.isoformat(timespec="seconds"),
        record_count=count,
        payload_file=payload_name,
        payload_sha256=payload_sha,
        genesis_hash=genesis,
        tip_hash=tip_hash if count else genesis,
        purged=False,
    )
    write_json(archive_dir / "archive_manifest.json", manifest.to_dict())

    purged_counts: Dict[str, int] = {}
    if purge_archived:
        if not confirm_purge:
            return ArchiveResult(
                ok=False,
                archive_dir=str(archive_dir),
                status="PURGE_REFUSED",
                message="已生成归档，但删除线上数据需要同时传入 --purge-archived --confirm",
                manifest=manifest.to_dict(),
            )
        # 先验真再 purge
        verify = verify_audit_archive(archive_dir)
        if not verify.ok:
            return ArchiveResult(
                ok=False,
                archive_dir=str(archive_dir),
                status="PURGE_ABORTED",
                message=f"归档验真失败，拒绝 purge: {verify.message}",
                manifest=manifest.to_dict(),
            )
        purged_counts = _purge_archived(db, window_start, window_end)
        manifest.purged = True
        write_json(archive_dir / "archive_manifest.json", manifest.to_dict())

    return ArchiveResult(
        ok=True,
        archive_dir=str(archive_dir),
        status="ARCHIVED",
        message=f"归档 {count} 条记录",
        manifest=manifest.to_dict(),
        purged_counts=purged_counts,
    )
