"""
SmartClass EAP — Enrollment Report Generator

Generates an HTML enrollment report showing per-student augmentation
quality, flagged students, and tier-level acceptance rates.
"""

import logging
import os
from datetime import datetime, timezone

import numpy as np

logger = logging.getLogger(__name__)


def generate_enrollment_report(
    student_stats: list[dict],
    pipeline_stats: dict,
    output_path: str,
    min_valid_variants: int = 10,
) -> str:
    """Generate an HTML enrollment quality report.

    Args:
        student_stats: List of per-student dicts with keys:
            student_id, name, roll_number, variant_count, quality_score,
            and optionally flag_reason.
        pipeline_stats: Aggregate pipeline statistics with keys:
            total, enrolled, failed_detection, low_variant_count,
            total_variants_accepted, total_variants_rejected,
            duration_seconds.
        output_path: Path to write the HTML report file.
        min_valid_variants: Variant-count floor below which a student is
            flagged for manual re-enrollment. Should be passed from
            ``pipeline.min_valid_variants`` so the report and the pipeline
            agree; the default only matches the shipped config.

    Returns:
        Absolute path to the generated report.

    Raises:
        IOError: If the report file cannot be written.
    """
    variant_counts = [s["variant_count"] for s in student_stats]
    flagged_students = [s for s in student_stats if s["variant_count"] < min_valid_variants]

    # Compute summary metrics
    total_students = len(student_stats)
    avg_variants = float(np.mean(variant_counts)) if variant_counts else 0.0

    accept_total = pipeline_stats.get("total_variants_accepted", 0)
    reject_total = pipeline_stats.get("total_variants_rejected", 0)
    accept_rate = accept_total / max(1, accept_total + reject_total)

    duration = pipeline_stats.get("duration_seconds", 0)
    duration_str = _format_duration(duration)

    # Build flagged students table rows
    flagged_rows = ""
    for s in flagged_students:
        reason = s.get("flag_reason", "low_variants")
        flagged_rows += (
            f"    <tr>\n"
            f"      <td>{_esc(s['student_id'])}</td>\n"
            f"      <td>{_esc(s['name'])}</td>\n"
            f"      <td>{_esc(s['roll_number'])}</td>\n"
            f'      <td class="warn">{s["variant_count"]}</td>\n'
            f"      <td>{_esc(reason)}</td>\n"
            f"    </tr>\n"
        )

    # Variant count distribution (simple text-based)
    bins = [0, 5, 10, 15, 20, 25, 30, 35, 40, 50, 100]
    hist_rows = ""
    if variant_counts:
        counts, _ = np.histogram(variant_counts, bins=bins)
        for i, count in enumerate(counts):
            label = f"{bins[i]}-{bins[i + 1] - 1}"
            pct = count / max(1, total_students) * 100
            bar_width = int(pct * 3)
            hist_rows += (
                f"    <tr>\n"
                f"      <td>{label}</td>\n"
                f"      <td>{count}</td>\n"
                f"      <td>{pct:.1f}%</td>\n"
                f'      <td><div class="bar" style="width:{bar_width}px"></div></td>\n'
                f"    </tr>\n"
            )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>SmartClass Enrollment Report</title>
  <style>
    body {{ font-family: 'Segoe UI', Tahoma, sans-serif; margin: 20px; background: #f5f5f5; }}
    h1 {{ color: #1a237e; }}
    h2 {{ color: #283593; border-bottom: 2px solid #e8eaf6; padding-bottom: 8px; }}
    table {{ border-collapse: collapse; width: 100%; margin-bottom: 24px; background: white; }}
    th, td {{ border: 1px solid #c5cae9; padding: 8px 12px; text-align: left; }}
    th {{ background: #e8eaf6; color: #1a237e; }}
    .warn {{ color: #d32f2f; font-weight: bold; }}
    .good {{ color: #2e7d32; font-weight: bold; }}
    .bar {{ background: #3f51b5; height: 16px; border-radius: 3px; }}
    .summary-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 24px; }}
    .summary-card {{ background: white; border: 1px solid #c5cae9; border-radius: 8px; padding: 16px; text-align: center; }}
    .summary-card .value {{ font-size: 2em; font-weight: bold; color: #1a237e; }}
    .summary-card .label {{ color: #666; margin-top: 4px; }}
    .timestamp {{ color: #999; font-size: 0.9em; }}
  </style>
</head>
<body>
  <h1>SmartClass Enrollment Augmentation Report</h1>
  <p class="timestamp">Generated: {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}</p>

  <div class="summary-grid">
    <div class="summary-card">
      <div class="value">{pipeline_stats.get("enrolled", 0)}</div>
      <div class="label">Students Enrolled</div>
    </div>
    <div class="summary-card">
      <div class="value">{avg_variants:.1f}</div>
      <div class="label">Avg Variants / Student</div>
    </div>
    <div class="summary-card">
      <div class="value">{accept_rate:.1%}</div>
      <div class="label">Variant Accept Rate</div>
    </div>
  </div>

  <h2>Pipeline Summary</h2>
  <table>
    <tr><td>Total Students in Input</td><td>{pipeline_stats.get("total", 0)}</td></tr>
    <tr><td>Successfully Enrolled</td><td class="good">{pipeline_stats.get("enrolled", 0)}</td></tr>
    <tr><td>Failed (No Face Detected)</td><td class="warn">{pipeline_stats.get("failed_detection", 0)}</td></tr>
    <tr><td>Low Variant Count Alerts (&lt; {min_valid_variants})</td><td class="warn">{pipeline_stats.get("low_variant_count", 0)}</td></tr>
    <tr><td>Total Variants Accepted</td><td>{accept_total}</td></tr>
    <tr><td>Total Variants Rejected</td><td>{reject_total}</td></tr>
    <tr><td>Variant Accept Rate</td><td>{accept_rate:.1%}</td></tr>
    <tr><td>Duration</td><td>{duration_str}</td></tr>
  </table>

  <h2>Variant Count Distribution</h2>
  <table>
    <tr><th>Range</th><th>Count</th><th>Percentage</th><th>Bar</th></tr>
{hist_rows}
  </table>

  <h2>Students Requiring Manual Re-Enrollment ({len(flagged_students)})</h2>
  <table>
    <tr><th>Student ID</th><th>Name</th><th>Roll No</th><th>Variants</th><th>Issue</th></tr>
{flagged_rows if flagged_rows else '    <tr><td colspan="5" style="text-align:center; color:#2e7d32;">No students flagged — all meet minimum threshold.</td></tr>'}
  </table>

</body>
</html>"""

    try:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)
    except OSError as e:
        raise OSError(f"Failed to write enrollment report to {output_path}: {e}") from e

    logger.info("Enrollment report generated: %s", output_path)
    return os.path.abspath(output_path)


def _esc(text: str) -> str:
    """Escape HTML special characters.

    Args:
        text: Raw string to escape.

    Returns:
        HTML-safe string.
    """
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _format_duration(seconds: float) -> str:
    """Format duration in seconds to human-readable string.

    Args:
        seconds: Duration in seconds.

    Returns:
        Formatted string like "2h 47m 33s".
    """
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = int(seconds // 60)
    secs = int(seconds % 60)
    if minutes < 60:
        return f"{minutes}m {secs}s"
    hours = minutes // 60
    mins = minutes % 60
    return f"{hours}h {mins}m {secs}s"
