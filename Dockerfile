# ── Stage 1: dependency builder ───────────────────────────
FROM python:3.14-slim AS builder

WORKDIR /build

# Install build tools only in this stage
RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --upgrade pip \
 && pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir --prefix=/install gunicorn


# ── Stage 2: production image ─────────────────────────────
FROM python:3.14-slim AS production

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    # Flask / Gunicorn
    FLASK_ENV=production \
    GUNICORN_WORKERS=4 \
    GUNICORN_THREADS=2 \
    GUNICORN_TIMEOUT=120 \
    PORT=8080

# Create a non-root user for security
RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

WORKDIR /app

# Copy installed packages from builder stage
COPY --from=builder /install /usr/local

# Copy application source
COPY --chown=appuser:appgroup app.py        ./app.py
COPY --chown=appuser:appgroup templates/    ./templates/
COPY --chown=appuser:appgroup static/       ./static/

# Create the db directory with correct ownership
RUN mkdir -p /app/db && chown appuser:appgroup /app/db

# Mount point for the SQLite database (use a named volume in production)
VOLUME ["/app/db"]

USER appuser

EXPOSE 8080

# Entrypoint: initialise the DB then hand off to gunicorn
CMD ["sh", "-c", \
     "python -c 'from app import init_db; init_db()' && \
      exec gunicorn \
        --bind 0.0.0.0:${PORT} \
        --workers ${GUNICORN_WORKERS} \
        --threads ${GUNICORN_THREADS} \
        --timeout ${GUNICORN_TIMEOUT} \
        --access-logfile - \
        --error-logfile - \
        app:app"]
