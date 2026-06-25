"""
dpdp_purge.py - DPDP retention purge utility for SmartClass edge node.

Yearly cron script to enforce retention on:
- SQLite offline queue (pending_events.created)
- audit.log JSONL records (ts)

Usage:
  python dpdp_purge.py --config config/edge_config.yaml
  python dpdp_purge.py --config config/edge_config.yaml --dry-run
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sqlite3
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

logger = logging.getLogger("dpdp_purge")


def _load_config(config_path: str) -> dict:
    with open(config_path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _get_retention_months(cfg: dict) -> int:
    # Support both top-level and grouped retention config.
    dpdp_cfg = cfg.get("dpdp", {}) if isinstance(cfg.get("dpdp", {}), dict) else {}
    val = dpdp_cfg.get("retention_months", cfg.get("retention_months", 12))
    try:
        months = int(val)
    except (TypeError, ValueError):
        months = 12
    return max(months, 1)


def _get_db_path(cfg: dict) -> str:
    # Prefer top-level offline_queue, then fallback to central.offline_queue.
    offq = (
        cfg.get("offline_queue", {})
        if isinstance(cfg.get("offline_queue", {}), dict)
        else {}
    )
    if "db_path" in offq:
        return str(offq["db_path"])

    central_cfg = (
        cfg.get("central", {}) if isinstance(cfg.get("central", {}), dict) else {}
    )
    central_offq = (
        central_cfg.get("offline_queue", {})
        if isinstance(central_cfg.get("offline_queue", {}), dict)
        else {}
    )
    return str(central_offq.get("db_path", "data/offline_queue.db"))


def _get_audit_log_path(cfg: dict) -> str:
    central_cfg = (
        cfg.get("central", {}) if isinstance(cfg.get("central", {}), dict) else {}
    )
    return str(central_cfg.get("audit_log_path", "data/audit.log"))


def _cutoff_ts(retention_months: int) -> float:
    # Approximate month to 30 days for operational retention enforcement.
    return time.time() - (retention_months * 30 * 24 * 60 * 60)


def purge_sqlite(db_path: str, cutoff: float, dry_run: bool) -> int:
    if not os.path.exists(db_path):
        logger.info("SQLite DB not found, skipping: %s", db_path)
        return 0

    con = sqlite3.connect(db_path)
    try:
        row = con.execute(
            "SELECT COUNT(*) FROM pending_events WHERE created < ?",
            (cutoff,),
        ).fetchone()
        to_delete = int(row[0] if row else 0)

        if dry_run:
            logger.info("[dry-run] SQLite pending_events to purge: %d", to_delete)
            return to_delete

        con.execute("DELETE FROM pending_events WHERE created < ?", (cutoff,))
        con.commit()
        logger.info("SQLite pending_events purged: %d", to_delete)
        return to_delete
    finally:
        con.close()


def purge_audit_log(audit_path: str, cutoff: float, dry_run: bool) -> int:
    if not os.path.exists(audit_path):
        logger.info("audit.log not found, skipping: %s", audit_path)
        return 0

    keep_lines: list[str] = []
    purged = 0

    with open(audit_path, encoding="utf-8") as src:
        for raw in src:
            line = raw.rstrip("\n")
            if not line:
                continue
            try:
                rec = json.loads(line)
                ts = float(rec.get("ts", 0.0))
            except Exception:
                # Keep malformed lines to avoid accidental data destruction.
                keep_lines.append(line)
                continue

            if ts < cutoff:
                purged += 1
            else:
                keep_lines.append(line)

    if dry_run:
        logger.info("[dry-run] audit.log records to purge: %d", purged)
        return purged

    audit_parent = Path(audit_path).parent
    if str(audit_parent):
        audit_parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        "w", delete=False, encoding="utf-8", dir=str(audit_parent or ".")
    ) as tmp:
        for line in keep_lines:
            tmp.write(line + "\n")
        tmp_path = tmp.name

    os.replace(tmp_path, audit_path)
    logger.info("audit.log records purged: %d", purged)
    return purged


def write_purge_record(record_path: str, records_deleted: int, dry_run: bool) -> None:
    if dry_run:
        return

    payload = {
        "purge_date": datetime.now(timezone.utc).isoformat(),
        "records_deleted": int(records_deleted),
    }
    with open(record_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(description="DPDP retention purge utility")
    parser.add_argument(
        "--config", default="config/edge_config.yaml", help="Path to edge config"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print purge counts without deleting"
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    cfg = _load_config(args.config)
    retention_months = _get_retention_months(cfg)
    cutoff = _cutoff_ts(retention_months)

    db_path = _get_db_path(cfg)
    audit_path = _get_audit_log_path(cfg)

    sqlite_purged = purge_sqlite(db_path, cutoff, args.dry_run)
    audit_purged = purge_audit_log(audit_path, cutoff, args.dry_run)
    total_purged = sqlite_purged + audit_purged

    logger.info(
        "DPDP purge complete at %s | retention_months=%d | records_deleted=%d",
        datetime.now(timezone.utc).isoformat(),
        retention_months,
        total_purged,
    )

    write_purge_record("purge_record.json", total_purged, args.dry_run)

    if args.dry_run:
        print(
            json.dumps(
                {
                    "dry_run": True,
                    "retention_months": retention_months,
                    "sqlite_records": sqlite_purged,
                    "audit_records": audit_purged,
                    "records_deleted": total_purged,
                },
                ensure_ascii=False,
            )
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
