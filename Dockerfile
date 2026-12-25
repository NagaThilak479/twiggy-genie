# Twiggy Genie — Hugging Face Spaces Docker Image (FastAPI + Streamable HTTP MCP)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ENVIRONMENT=production \
    PORT=7860 \
    DATASET_DIR=/app/dataset/twiggy_genie_v1

# Non-root user compatible with Hugging Face Spaces runtime (uid 1000)
RUN useradd -m -u 1000 user

WORKDIR /app

# Install Python dependencies first for better layer caching
COPY --chown=user:user backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy backend source and seed dataset
COPY --chown=user:user backend ./backend
COPY --chown=user:user dataset ./dataset

USER user

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import os, urllib.request; port=os.getenv('PORT','7860'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)" || exit 1

# Initialize database schema & idempotently seed dataset, then launch single-worker Uvicorn on 0.0.0.0:7860
CMD ["sh", "-c", "python backend/scripts/seed_db.py && exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-7860} --workers 1"]
