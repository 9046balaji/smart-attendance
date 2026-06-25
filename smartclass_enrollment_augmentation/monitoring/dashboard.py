"""
Dashboard Generation

Produces HTML and JSON dashboards for monitoring batch progress,
enrollment metrics, health status, and performance analysis.
"""

import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def generate_html_dashboard(
    batch_metrics: dict,
    health_report: dict | None = None,
    profiler_summary: dict | None = None,
    output_path: str = "monitoring_dashboard.html",
) -> str:
    """Generate a comprehensive HTML monitoring dashboard.

    Args:
        batch_metrics: Metrics dict from MetricsCollector.export_batch_metrics_json()
        health_report: Health report dict
        profiler_summary: Profiler summary dict
        output_path: Where to write the HTML file

    Returns:
        Absolute path to the generated dashboard.
    """

    enrollment = batch_metrics.get("enrollment", {})
    variants = batch_metrics.get("variants", {})
    quality = batch_metrics.get("quality", {})
    restoration = batch_metrics.get("restoration", {})
    tiers = batch_metrics.get("tiers", {})
    hub_io = batch_metrics.get("hub_io", {})

    # Color coding for metrics
    def get_metric_color(
        value: float, warning: float, critical: float, higher_better: bool = True
    ):
        if higher_better:
            if value < critical:
                return "#dc3545"  # Red
            elif value < warning:
                return "#ffc107"  # Yellow
            else:
                return "#28a745"  # Green
        elif value > critical:
            return "#dc3545"  # Red
        elif value > warning:
            return "#ffc107"  # Yellow
        else:
            return "#28a745"  # Green

    enrollment_color = get_metric_color(enrollment.get("success_rate", 0.0), 0.90, 0.70)
    variant_color = get_metric_color(variants.get("acceptance_rate", 0.0), 0.65, 0.45)
    quality_pass_rate = (
        quality.get("pass_count", 0)
        / (
            quality.get("pass_count", 0)
            + quality.get("flag_count", 0)
            + quality.get("reject_count", 0)
        )
        if sum(
            [quality.get(k, 0) for k in ["pass_count", "flag_count", "reject_count"]]
        )
        > 0
        else 0.0
    )
    quality_color = get_metric_color(quality_pass_rate, 0.80, 0.60)

    # Tier table rows
    tier_rows = ""
    for tier_name, tier_data in tiers.items():
        success_val = tier_data.get("success_rate", 0.0)
        t_color = "#28a745" if success_val >= 0.95 else "#ffc107"
        tier_rows += f"""
        <tr>
            <td>{tier_name}</td>
            <td>{tier_data.get('total_invocations', 0)}</td>
            <td>{tier_data.get('successful_invocations', 0)}</td>
            <td style="color: {t_color}">{success_val:.1%}</td>
            <td>{tier_data.get('mean_time', 0):.2f}s</td>
            <td>{tier_data.get('min_time', 0):.2f}s</td>
            <td>{tier_data.get('max_time', 0):.2f}s</td>
            <td>{tier_data.get('total_variants', 0)}</td>
        </tr>
        """

    # Bottleneck tiers (from profiler if available)
    bottleneck_section = ""
    if profiler_summary:
        bottleneck_rows = ""
        for bottleneck in profiler_summary.get("bottleneck_tiers", []):
            bottleneck_rows += f"""
            <tr>
                <td>{bottleneck.get('tier')}</td>
                <td style="color: #dc3545;">{bottleneck.get('mean_latency_sec', 0):.2f}s</td>
            </tr>
            """

        if bottleneck_rows:
            bottleneck_section = f"""
            <div style="margin-top: 20px;">
                <h3>🔍 Performance Bottlenecks</h3>
                <table style="width: 100%; border-collapse: collapse;">
                    <thead style="background-color: #f0f0f0;">
                        <tr>
                            <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">Tier</th>
                            <th style="padding: 10px; border: 1px solid #ddd; text-align: right;">Mean Latency</th>
                        </tr>
                    </thead>
                    <tbody>
                        {bottleneck_rows}
                    </tbody>
                </table>
            </div>
            """

    # Health report section
    health_section = ""
    if health_report:
        health_checks = health_report.get("checks", [])
        check_rows = ""
        for check in health_checks:
            status_color = {
                "healthy": "#28a745",
                "degraded": "#ffc107",
                "critical": "#dc3545",
            }.get(check.get("status"), "#6c757d")

            check_rows += f"""
            <tr>
                <td>{check.get('check_name')}</td>
                <td style="color: {status_color}; font-weight: bold;">{check.get('status')}</td>
                <td>{check.get('message')}</td>
            </tr>
            """

        if check_rows:
            health_section = f"""
            <div style="margin-top: 20px;">
                <h3>💚 System Health</h3>
                <table style="width: 100%; border-collapse: collapse;">
                    <thead style="background-color: #f0f0f0;">
                        <tr>
                            <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">Check</th>
                            <th style="padding: 10px; border: 1px solid #ddd; text-align: center;">Status</th>
                            <th style="padding: 10px; border: 1px solid #ddd; text-align: left;">Details</th>
                        </tr>
                    </thead>
                    <tbody>
                        {check_rows}
                    </tbody>
                </table>
            </div>
            """

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="UTF-8">
        <title>SmartClass EAP Monitoring Dashboard</title>
        <style>
            body {{
                font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
                margin: 20px;
                background-color: #f5f5f5;
            }}
            .container {{
                max-width: 1400px;
                margin: 0 auto;
                background-color: white;
                padding: 20px;
                border-radius: 8px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            }}
            h1 {{
                color: #333;
                border-bottom: 3px solid #0066cc;
                padding-bottom: 10px;
            }}
            h2 {{
                color: #555;
                margin-top: 30px;
            }}
            h3 {{
                color: #666;
            }}
            .metrics-grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
                gap: 20px;
                margin: 20px 0;
            }}
            .metric-card {{
                background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
                color: white;
                padding: 20px;
                border-radius: 8px;
                box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            }}
            .metric-value {{
                font-size: 32px;
                font-weight: bold;
                margin: 10px 0;
            }}
            .metric-label {{
                font-size: 14px;
                opacity: 0.9;
            }}
            table {{
                width: 100%;
                border-collapse: collapse;
                margin: 15px 0;
            }}
            thead {{
                background-color: #f0f0f0;
            }}
            th {{
                padding: 12px;
                text-align: left;
                font-weight: 600;
                border-bottom: 2px solid #ddd;
            }}
            td {{
                padding: 10px;
                border: 1px solid #ddd;
            }}
            tr:nth-child(even) {{
                background-color: #fafafa;
            }}
            .timestamp {{
                color: #999;
                font-size: 12px;
                margin-top: 20px;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <h1>📊 SmartClass EAP Monitoring Dashboard</h1>

            <div style="color: #666; font-size: 14px; margin-bottom: 20px;">
                <strong>Batch ID:</strong> {batch_metrics.get('batch_id', 'N/A')}<br>
                <strong>Started:</strong> {batch_metrics.get('start_timestamp', 'N/A')}<br>
                <strong>Duration:</strong> {batch_metrics.get('total_duration_seconds', 0):.2f}s
            </div>

            <h2>📈 Key Metrics</h2>
            <div class="metrics-grid">
                <div class="metric-card"
                     style="background: linear-gradient(135deg, {enrollment_color}, {enrollment_color});">
                    <div class="metric-label">Enrollment Success Rate</div>
                    <div class="metric-value">{enrollment.get('success_rate', 0):.1%}</div>
                    <div class="metric-label">
                        {enrollment.get('successfully_enrolled', 0)} / {enrollment.get('total_students', 0)}
                    </div>
                </div>
                <div class="metric-card"
                     style="background: linear-gradient(135deg, {variant_color}, {variant_color});">
                    <div class="metric-label">Variant Acceptance Rate</div>
                    <div class="metric-value">{variants.get('acceptance_rate', 0):.1%}</div>
                    <div class="metric-label">
                        {variants.get('total_accepted', 0)} accepted / {variants.get('total_rejected', 0)} rejected
                    </div>
                </div>
                <div class="metric-card"
                     style="background: linear-gradient(135deg, {quality_color}, {quality_color});">
                    <div class="metric-label">Source Quality Pass Rate</div>
                    <div class="metric-value">{quality_pass_rate:.1%}</div>
                    <div class="metric-label">
                        PASS: {quality.get('pass_count', 0)},
                        FLAG: {quality.get('flag_count', 0)},
                        REJECT: {quality.get('reject_count', 0)}
                    </div>
                </div>
                <div class="metric-card" style="background: linear-gradient(135deg, #667eea, #764ba2);">
                    <div class="metric-label">Avg Processing Time</div>
                    <div class="metric-value">{enrollment.get('avg_time_per_student', 0):.1f}s</div>
                    <div class="metric-label">per student</div>
                </div>
            </div>

            <h2>🔧 Augmentation Tiers Performance</h2>
            <table>
                <thead>
                    <tr>
                        <th>Tier</th>
                        <th>Invocations</th>
                        <th>Successful</th>
                        <th>Success Rate</th>
                        <th>Mean Time</th>
                        <th>Min Time</th>
                        <th>Max Time</th>
                        <th>Total Variants</th>
                    </tr>
                </thead>
                <tbody>
                    {tier_rows}
                </tbody>
            </table>

            <h2>🧪 Validation & Quality</h2>
            <table>
                <tr>
                    <td><strong>Total Variants Accepted</strong></td>
                    <td>{variants.get('total_accepted', 0)}</td>
                </tr>
                <tr>
                    <td><strong>Total Variants Rejected</strong></td>
                    <td>{variants.get('total_rejected', 0)}</td>
                </tr>
                <tr>
                    <td><strong>Low Variant Alerts</strong></td>
                    <td>{quality.get('low_variant_alerts', 0)}</td>
                </tr>
                <tr>
                    <td><strong>Restoration Attempted</strong></td>
                    <td>{restoration.get('attempted', 0)}</td>
                </tr>
                <tr>
                    <td><strong>Restoration Applied</strong></td>
                    <td>{restoration.get('applied', 0)}</td>
                </tr>
                <tr>
                    <td><strong>Hub Embeddings Stored</strong></td>
                    <td>{hub_io.get('embeddings_stored', 0)}</td>
                </tr>
            </table>

            {health_section}
            {bottleneck_section}

            <div class="timestamp">
                Generated: {datetime.now().isoformat()}
            </div>
        </div>
    </body>
    </html>
    """

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_content)
        logger.info("HTML dashboard generated: %s", output_path)
        return output_path
    except OSError as e:
        logger.error("Failed to write dashboard to %s: %s", output_path, e)
        raise


def generate_json_dashboard(
    batch_metrics: dict,
    health_report: dict | None = None,
    profiler_summary: dict | None = None,
    output_path: str = "monitoring_dashboard.json",
) -> str:
    """Generate a comprehensive JSON monitoring report.

    Args:
        batch_metrics: Metrics dict
        health_report: Health report dict
        profiler_summary: Profiler summary dict
        output_path: Where to write the JSON file

    Returns:
        Absolute path to the generated report.
    """

    report = {
        "timestamp": datetime.now().isoformat(),
        "batch_metrics": batch_metrics,
        "health_report": health_report or {},
        "profiler_summary": profiler_summary or {},
    }

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        logger.info("JSON dashboard generated: %s", output_path)
        return output_path
    except OSError as e:
        logger.error("Failed to write JSON dashboard to %s: %s", output_path, e)
        raise
