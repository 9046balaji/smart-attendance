"""CLI tool to migrate student_map.json to schema envelope v1.

Usage:
  python migrate_student_map.py --map path/to/student_map.json --dim 512 --model w600k_mbf.onnx
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime

from utils.bundle_migration import migrate_student_map_payload


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Migrate student_map.json to schema envelope v1"
    )
    parser.add_argument("--map", required=True, help="Path to student_map.json")
    parser.add_argument(
        "--dim", type=int, default=512, help="Embedding dimension (default 512)"
    )
    parser.add_argument(
        "--model", default="w600k_mbf.onnx", help="Model name to embed in payload"
    )
    parser.add_argument(
        "--output", default="", help="Output path (default: overwrite input)"
    )
    parser.add_argument(
        "--backup",
        action="store_true",
        help="Create timestamped backup before overwrite",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Validate/migrate without writing file"
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    map_path = os.path.abspath(args.map)

    if not os.path.isfile(map_path):
        raise FileNotFoundError(f"student_map.json not found: {map_path}")

    with open(map_path, encoding="utf-8") as f:
        raw_map = json.load(f)

    migrated = migrate_student_map_payload(
        raw_map,
        embedding_dim=args.dim,
        model_name=args.model,
        target_schema_version=1,
    )

    out_path = os.path.abspath(args.output) if args.output else map_path

    if args.dry_run:
        print("[OK] migration preview successful")
        print(f"[INFO] students: {len(migrated.get('students', []))}")
        print(f"[INFO] output : {out_path}")
        return

    if args.backup and out_path == map_path:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = f"{map_path}.{ts}.bak"
        with open(backup_path, "w", encoding="utf-8") as f:
            json.dump(raw_map, f, ensure_ascii=False, indent=2)
        print(f"[INFO] backup written: {backup_path}")

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(migrated, f, ensure_ascii=False, indent=2)

    print(f"[OK] migrated map written: {out_path}")


if __name__ == "__main__":
    main()
