# Dockerfile — SmartClass Edge Node v2.0
# Ref: 02_IMPLEMENTATION_ROADMAP.md §Phase 0 Deliverables — "Edge inference Docker image (optimized)"
#
# Build:
#   docker build -t smartclass-edge:latest .
#
# Run (with real camera + config):
#   docker run -d \
#     --name smartclass-edge \
#     -v /opt/smartclass/config:/opt/smartclass/config:ro \
#     -v /opt/smartclass/models:/opt/smartclass/models:ro \
#     -v /opt/smartclass/data:/opt/smartclass/data \
#     -v /opt/smartclass/certs:/opt/smartclass/certs:ro \
#     -v /opt/smartclass/logs:/opt/smartclass/logs \
#     -p 9100:9100 \
#     --restart unless-stopped \
#     smartclass-edge:latest

# ── Base image ────────────────────────────────────────────────────────────────
# Use official Python slim on arm64 for RPi5; same image works on amd64 (NUC)
FROM python:3.11-slim-bookworm

LABEL maintainer="SmartClass Attendance v2.0"
LABEL description="Edge face-recognition pipeline - SCRFD + ByteTrack + MobileFaceNet + FAISS"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DEFAULT_TIMEOUT=100 \
    PYTHONPATH=/opt/smartclass/src

ARG REQUIREMENTS_FILE=requirements.txt

# ── System deps ───────────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
        libglib2.0-0 \
        libsm6 \
        libxrender1 \
        libxext6 \
        libgl1 \
        ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# ── Python deps ───────────────────────────────────────────────────────────────
WORKDIR /opt/smartclass
COPY ${REQUIREMENTS_FILE} ./requirements.txt
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# ── Application code ──────────────────────────────────────────────────────────
COPY src/ ./src/

# ── Directory structure (volumes override at runtime) ─────────────────────────
RUN useradd --uid 1001 --create-home --shell /usr/sbin/nologin smartclass \
    && mkdir -p config models data logs certs \
    && chown -R smartclass:smartclass /opt/smartclass

USER smartclass

# ── Prometheus metrics port ───────────────────────────────────────────────────
EXPOSE 9100

# ── Health check — verify pipeline process is alive ──────────────────────────
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:9100/metrics')" \
    || exit 1

# ── Entrypoint ────────────────────────────────────────────────────────────────
CMD ["python", "src/main_pipeline.py", "--config", "/opt/smartclass/config/edge_config.yaml"]
