FROM arm64v8/python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/opt/smartclass/src

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libglib2.0-0 \
    libsm6 \
    libxrender1 \
    libxext6 \
    libgl1 \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    onnxruntime \
    opencv-python-headless \
    faiss-cpu \
    prometheus_client \
    redis \
    scipy \
    psutil \
    numpy

RUN useradd --uid 1001 --create-home --shell /bin/bash smartclass

WORKDIR /opt/smartclass/src

COPY src/ /opt/smartclass/src/
COPY models/ /opt/smartclass/models/

RUN mkdir -p /opt/smartclass/data /opt/smartclass/config \
    && chown -R smartclass:smartclass /opt/smartclass

USER smartclass

EXPOSE 9100 8080

ENTRYPOINT ["python", "/opt/smartclass/src/main_pipeline.py", "--config", "/opt/smartclass/config/edge_config.yaml"]
