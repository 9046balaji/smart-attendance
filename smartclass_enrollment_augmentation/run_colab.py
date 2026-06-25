"""
SmartClass EAP — Colab One-Command Runner

Wraps Colab runtime checks and launches enroll.py with GPU-oriented defaults.

Examples:
    python run_colab.py --input students.csv
    python run_colab.py --input students.csv --fast
    python run_colab.py --input students.csv --mode incremental --target 2026/CSE/A --compile-edge
    python run_colab.py --input students.csv --dry-run
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys


def _run(cmd: list[str]) -> int:
    return subprocess.call(cmd)


def _as_cli(cmd: list[str]) -> str:
    return " ".join(shlex.quote(c) for c in cmd)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run SmartClass EAP on Colab with safe defaults"
    )
    parser.add_argument("--input", required=True, help="Path to enrollment CSV")
    parser.add_argument(
        "--output", default="./faiss_bundle_colab/", help="Output bundle directory"
    )
    parser.add_argument(
        "--config", default="config/eap_config.yaml", help="Path to EAP config"
    )

    parser.add_argument(
        "--mode", choices=["full", "incremental", "update_student"], default="full"
    )
    parser.add_argument(
        "--student-id", default=None, help="Required for --mode update_student"
    )
    parser.add_argument(
        "--session-version", type=int, default=1, help="Temporal session version"
    )

    parser.add_argument(
        "--target", default=None, help="Hierarchy target for edge compile"
    )
    parser.add_argument(
        "--compile-edge",
        action="store_true",
        help="Compile edge bundle after enrollment",
    )
    parser.add_argument(
        "--edge-output", default=None, help="Edge bundle output directory"
    )

    parser.add_argument(
        "--save-variants", default=None, help="Optional variant output directory"
    )
    parser.add_argument("--tier3", action="store_true", help="Enable Tier-3")
    parser.add_argument("--no-tier2", action="store_true", help="Disable Tier-2")
    parser.add_argument("--resume", action="store_true", help="Resume from checkpoint")

    parser.add_argument(
        "--fast",
        action="store_true",
        help="Speed-first preset: disables Tier-2 and Tier-3 unless explicitly overridden",
    )
    parser.add_argument(
        "--skip-setup",
        action="store_true",
        help="Skip running colab_gpu_setup.py before enrollment",
    )
    parser.add_argument(
        "--write-config",
        action="store_true",
        help="Write detected GPU decision to config via colab_gpu_setup.py",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print commands only")

    args = parser.parse_args()

    if args.mode == "update_student" and not args.student_id:
        parser.error("--mode update_student requires --student-id")

    if args.compile_edge and not args.target:
        parser.error("--compile-edge requires --target")

    # 1) Optional runtime setup check.
    setup_cmd = [
        sys.executable,
        "colab_gpu_setup.py",
        "--config",
        args.config,
        "--models-dir",
        "models",
    ]
    if args.write_config:
        setup_cmd.append("--write-config")

    # 2) Build enroll command.
    enroll_cmd: list[str] = [
        sys.executable,
        "enroll.py",
        "--config",
        args.config,
        "--input",
        args.input,
        "--output",
        args.output,
        "--mode",
        args.mode,
        "--session-version",
        str(args.session_version),
        "--gpu",
    ]

    if args.student_id:
        enroll_cmd.extend(["--student-id", args.student_id])
    if args.target:
        enroll_cmd.extend(["--target", args.target])
    if args.compile_edge:
        enroll_cmd.append("--compile-edge")
    if args.edge_output:
        enroll_cmd.extend(["--edge-output", args.edge_output])
    if args.save_variants:
        enroll_cmd.extend(["--save-variants", args.save_variants])
    if args.resume:
        enroll_cmd.append("--resume")

    # Speed-first preset
    if args.fast:
        if not args.no_tier2:
            args.no_tier2 = True
        if not args.tier3:
            # Tier-3 stays disabled unless explicitly requested
            pass

    if args.no_tier2:
        enroll_cmd.append("--no-tier2")

    if args.tier3:
        enroll_cmd.append("--tier3")
    else:
        enroll_cmd.append("--no-tier3")

    print("=" * 80)
    print("SmartClass EAP Colab Runner")
    print("=" * 80)

    if not args.skip_setup:
        print(f"[setup]  {_as_cli(setup_cmd)}")
    else:
        print("[setup]  skipped")
    print(f"[enroll] {_as_cli(enroll_cmd)}")

    if args.dry_run:
        return

    if not args.skip_setup:
        rc = _run(setup_cmd)
        if rc != 0:
            print(f"[ERROR] colab_gpu_setup.py failed with exit code {rc}")
            raise SystemExit(rc)

    rc = _run(enroll_cmd)
    if rc != 0:
        print(f"[ERROR] enroll.py failed with exit code {rc}")
        raise SystemExit(rc)

    print("[OK] Colab enrollment run completed")


if __name__ == "__main__":
    main()
