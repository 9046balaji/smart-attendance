#!/usr/bin/env python3
"""
SmartClass EAP — Edge Bundle Compiler CLI

Compiles FAISS bundles from the Hub (PostgreSQL) database for classroom
deployment. Supports flexible target paths.

Usage:
    python compile_edge.py --target 2026/CSE/CSE/A --output ./bundles/room_101/
    python compile_edge.py --target 2026/CSE/CSE   --output ./bundles/cse_dept/
    python compile_edge.py --target ALL             --output ./bundles/university/

Environment:
    DATABASE_URL — PostgreSQL connection URL (required unless --db-url given)

Output bundle contains:
    faiss_index.bin       — FAISS IndexFlatIP (512-dim, L2-normalised)
    student_map.json      — Schema v2 with multi-session embedding_indices
    bundle_manifest.json  — SHA-256 checksums + metadata
"""

import argparse
import logging
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SmartClass EAP — Compile FAISS edge bundle from Hub database",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python compile_edge.py --target 2026/CSE/CSE/A --output ./bundles/room_101/
  python compile_edge.py --target 2026/CSE/CSE   --output ./bundles/cse_dept/
  python compile_edge.py --target ALL             --output ./bundles/university/
        """,
    )
    parser.add_argument(
        "--target",
        required=True,
        help="Hierarchy path (e.g. '2026/CSE/CSE/A') or 'ALL'",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output directory for the compiled FAISS bundle",
    )
    parser.add_argument(
        "--db-url",
        default=None,
        help="PostgreSQL URL — overrides DATABASE_URL env var",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    print("[EAP] Edge Bundle Compiler")
    print(f"[EAP] Target : {args.target}")
    print(f"[EAP] Output : {args.output}")
    print()

    # Connect to Hub database
    try:
        from hub.database_manager import DatabaseManager
        db = DatabaseManager(args.db_url)
    except ImportError as e:
        print(
            f"[ERROR] Hub database dependencies missing: {e}\n"
            "Install with: pip install sqlalchemy pgvector 'psycopg[binary]'",
            file=sys.stderr,
        )
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] Database connection failed: {e}", file=sys.stderr)
        sys.exit(1)

    # Compile the bundle
    try:
        from edge.edge_compiler import compile_edge_bundle
        out_path = compile_edge_bundle(args.target, args.output, db)
        print(f"[EAP] Edge bundle compiled → {out_path}")
    except Exception as e:
        logging.error("Edge compilation failed: %s", e, exc_info=True)
        print(f"[ERROR] Compilation failed: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
