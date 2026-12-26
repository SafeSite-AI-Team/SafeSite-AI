# =============================================================================
# SafeSite AI Backend — Render-Compatible CPU-Only Production Dockerfile
# =============================================================================
# Build context: backend/
# Pin Python 3.11 to match verified project compatibility (pyproject.toml).
# NEVER set KMP_DUPLICATE_LIB_OK in this image or in runtime env vars.
#
# LICENSING NOTICE — Ultralytics YOLO26n (AGPL-3.0):
# INSTALL_ULTRALYTICS defaults to "false" so AGPL-3.0 code is NOT bundled
# without explicit opt-in. Set --build-arg INSTALL_ULTRALYTICS=true ONLY for
# academic/research/AGPL-compliant use or with an Ultralytics Enterprise license.
# =============================================================================

FROM python:3.11-slim

ARG INSTALL_ULTRALYTICS=false

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000 \
    HOST=0.0.0.0

WORKDIR /app

# libgomp1 provides OpenMP runtime required by faiss-cpu and CPU PyTorch.
# Only install OpenGL/GLib GUI deps if Ultralytics is explicitly opted in.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && if [ "$INSTALL_ULTRALYTICS" = "true" ]; then \
         apt-get install -y --no-install-recommends libgl1 libglib2.0-0; \
       fi \
    && rm -rf /var/lib/apt/lists/*

# Pre-install CPU-only PyTorch wheels so sentence-transformers never downloads
# multi-GB CUDA wheels on Linux.
RUN pip install --index-url https://download.pytorch.org/whl/cpu \
      "torch>=2.5.0,<3.0.0" \
      "torchvision>=0.20.0,<1.0.0"

COPY requirements.txt ./
RUN pip install -r requirements.txt

# Optional opt-in Ultralytics install (keeps opencv-python-headless clean).
RUN if [ "$INSTALL_ULTRALYTICS" = "true" ]; then \
      pip install "ultralytics>=8.3.0,<9.0.0" \
      && (pip uninstall -y opencv-python || true) \
      && pip install --force-reinstall --no-deps "opencv-python-headless>=4.10.0,<5.0.0"; \
    fi

# Copy application code and empty storage layout only (.dockerignore blocks secrets/media).
COPY pyproject.toml ./
COPY app ./app

# Create non-root runtime user and default storage folders.
RUN groupadd --gid 10001 appuser \
    && useradd --uid 10001 --gid appuser --shell /usr/sbin/nologin --create-home appuser \
    && mkdir -p /app/storage/uploads \
                /app/storage/evidence \
                /app/storage/reports \
                /app/storage/documents \
                /app/storage/faiss \
                /app/storage/models \
                /var/data/safesite_ai \
    && chown -R appuser:appuser /app /var/data/safesite_ai

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; port = os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/api/v1/health', timeout=4).read()" || exit 1

# Preserve single-worker execution for in-memory rate limiter, WorkerManager,
# and local FAISS sidecar files. Set FORWARDED_ALLOW_IPS=* only behind Render's proxy.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
