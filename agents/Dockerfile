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

# Install dependencies into a virtual environment
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --upgrade pip && \
    /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# ============================================================================
# Stage 2: Runtime
# ============================================================================
FROM python:${PYTHON_VERSION}-slim-bookworm

ARG DEBIAN_FRONTEND=noninteractive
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

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    docker.io \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy venv from builder
COPY --from=builder /opt/venv /opt/venv

# Set PATH
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONHASHSEED=random \
    AGENT_NAME=${AGENT_NAME} \
    AGENT_UI_USER=admin \
    AGENT_UI_PASSWORD=changeme

# Copy agent code and shared utilities
COPY agents/smartclass_common /app/smartclass_common
COPY agents/${AGENT_NAME} /app/

# Create non-root user
RUN useradd -m -u 1000 -s /bin/bash agent-user && \
    chown -R agent-user:agent-user /app

USER agent-user

# Expose ports: Gradio UI + health check
EXPOSE 7860 8860

# Health check endpoint (HTTP)
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8860/health || exit 1

# Run the agent app
ENTRYPOINT ["python"]
CMD ["app.py"]
