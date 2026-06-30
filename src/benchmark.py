"""Minimal edge benchmark stub used by docker-compose test stack.

This keeps the edge container alive and exposes Prometheus metrics even when
camera/model runtime is not configured in local integration environments.
"""

import argparse
import logging
import time

from src.core.metrics import start_metrics_server, update_pipeline_metrics

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("benchmark")


def main() -> None:
    parser = argparse.ArgumentParser(description="SmartClass edge benchmark stub")
    parser.add_argument("--config", default="/opt/smartclass/config/edge_config.yaml")
    parser.add_argument("--frames", type=int, default=500)
    args = parser.parse_args()

    logger.info(
        "Starting benchmark stub with config=%s frames=%d", args.config, args.frames
    )
    start_metrics_server(9100)

    # Simulate frame processing metrics so dashboards remain functional in local stack tests.
    for i in range(max(args.frames, 1)):
        fps = 8.0 + (i % 5)
        update_pipeline_metrics(
            fps=fps,
            num_faces=1,
            num_recognized=1 if i % 10 == 0 else 0,
            detect_ms=18.0,
            recog_ms=6.0,
            active_tracks=1,
        )
        time.sleep(0.05)

    logger.info(
        "Benchmark frames complete; keeping process alive for compose health checks"
    )
    while True:
        time.sleep(30)


if __name__ == "__main__":
    main()
