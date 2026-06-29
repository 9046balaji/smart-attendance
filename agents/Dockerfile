# agents/Dockerfile — Parameterized Agent Service
# Single Dockerfile supporting all three agents via ARG AGENT_NAME
# Services: edge-diagnostics, FAISS index management, ops orchestration

ARG PYTHON_VERSION=3.11
ARG AGENT_NAME=edge-node-diagnostics-agent
ARG DEBIAN_FRONTEND=noninteractive

# ============================================================================
# Stage 1: Builder
# ============================================================================
FROM python:${PYTHON_VERSION}-slim-bookworm AS builder

ARG DEBIAN_FRONTEND=noninteractive

WORKDIR /build

# Install build tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements from specified agent
ARG AGENT_NAME
COPY agents/${AGENT_NAME}/requirements.txt .

# Install dependencies into target dir
RUN pip install --upgrade pip && \
    pip install --no-cache-dir --target=/app/deps -r requirements.txt

# ============================================================================
# Stage 2: Runtime
# ============================================================================
FROM gcr.io/distroless/python3-debian12

ARG AGENT_NAME=edge-node-diagnostics-agent
ARG BUILD_DATE
ARG VCS_REF
ARG VERSION=1.1.0

LABEL maintainer="SmartClass DevOps <devops@smartclass.io>"
LABEL org.opencontainers.image.created="${BUILD_DATE}"
LABEL org.opencontainers.image.title="SmartClass Agent"
LABEL org.opencontainers.image.description="AI-powered operational agent"
LABEL org.opencontainers.image.version="${VERSION}"
LABEL com.smartclass.agent_name="${AGENT_NAME}"
LABEL com.smartclass.service="agent"

WORKDIR /app

# Copy deps from builder
COPY --from=builder --chown=65532:65532 /app/deps /app/deps

# Set PATH
ENV PATH="/app/deps/bin:$PATH" \
    PYTHONPATH="/app/deps:/app" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONHASHSEED=random \
    AGENT_NAME=${AGENT_NAME} \
    AGENT_UI_USER=admin \
    AGENT_UI_PASSWORD=changeme

# Copy agent code and shared utilities
COPY --chown=65532:65532 agents/smartclass_common /app/smartclass_common
COPY --chown=65532:65532 agents/${AGENT_NAME} /app/

USER 65532:65532

# Expose ports: Gradio UI + health check
EXPOSE 7860 8860

# Health check endpoint (HTTP)
# Note: omitted for pure distroless, or replace with python script

# Run the agent app
ENTRYPOINT ["python"]
CMD ["app.py"]
