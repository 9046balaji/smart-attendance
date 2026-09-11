#!/usr/bin/env python3
"""
harvest_logs.py — Log Harvester & System Health Analyzer
SmartClass Attendance System

Collects and parses logs from Docker containers, edge vision outputs, backend audit logs,
and review queue crop directories to generate a unified JSON diagnostic report.
"""

import argparse
import json
import logging
import os
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("harvest_logs")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_OUTPUT_DIR = PROJECT_ROOT / "test_output"

def harvest_audit_logs(audit_log_path: Path) -> dict:
    """Parses audit logs in JSONL format."""
    records = []
    errors = []
    if audit_log_path.exists():
        with open(audit_log_path, "r", encoding="utf-8") as f:
            for line_idx, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    records.append(data)
                    if data.get("level") in ["ERROR", "CRITICAL"] or data.get("event") == "REJECTED":
                        errors.append(data)
                except json.JSONDecodeError:
                    pass
    return {"total_records": len(records), "error_records": len(errors), "sample_errors": errors[:10]}

def harvest_review_queue(review_queue_dir: Path) -> dict:
    """Inspects manual review queue crops and logs."""
    crops = list(review_queue_dir.glob("*.jpg")) + list(review_queue_dir.glob("*.png"))
    jsonl_file = review_queue_dir / "review_queue.jsonl"
    entries = []
    if jsonl_file.exists():
        with open(jsonl_file, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    try:
                        entries.append(json.loads(line.strip()))
                    except json.JSONDecodeError:
                        pass
    return {"crop_count": len(crops), "jsonl_entries": len(entries), "sample_entries": entries[:5]}

def harvest_docker_logs() -> dict:
    """Collects docker compose container logs if docker is active."""
    import subprocess
    try:
        res = subprocess.run(["docker", "compose", "logs", "--tail=50"], capture_output=True, text=True, cwd=str(PROJECT_ROOT))
        if res.returncode == 0:
            lines = res.stdout.splitlines()
            error_lines = [l for l in lines if "ERROR" in l or "EXCEPTION" in l or "Traceback" in l]
            return {"status": "available", "total_lines": len(lines), "error_lines_count": len(error_lines), "sample_errors": error_lines[:10]}
    except Exception as e:
        pass
    return {"status": "unavailable"}

def main():
    parser = argparse.ArgumentParser(description="Harvest logs and analyze system state.")
    parser.add_argument("--output", type=str, default=str(TEST_OUTPUT_DIR / "diagnostic_harvest.json"))
    args = parser.parse_args()
    
    logger.info("Harvesting system logs and diagnostic traces...")
    
    audit_log_file = PROJECT_ROOT / "smartclass_enrollment_augmentation" / "logs" / "audit_logs.jsonl"
    review_queue_dir = PROJECT_ROOT / "data" / "review_queue"
    
    harvest_summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "audit_logs": harvest_audit_logs(audit_log_file),
        "review_queue": harvest_review_queue(review_queue_dir),
        "docker_logs": harvest_docker_logs()
    }
    
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(harvest_summary, f, indent=2)
        
    logger.info(f"Diagnostic harvest report written to: {output_path}")
    print(json.dumps(harvest_summary, indent=2))

if __name__ == "__main__":
    main()
