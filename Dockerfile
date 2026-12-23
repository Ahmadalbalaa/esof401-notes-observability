# ---- Packaging: container image for the Notes service ----
FROM python:3.12-slim

# No .pyc files, unbuffered stdout so JSON logs appear immediately in `docker logs`
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /srv

# Install dependencies first so Docker can cache this layer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY wsgi.py .

# Run as an unprivileged user (security best practice)
RUN useradd --system --no-create-home appuser
USER appuser

EXPOSE 5000

# Container-level health check, uses the application's own /health endpoint
HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:5000/health', timeout=2)" || exit 1

# ONE worker + threads: notes and metrics are kept in memory, so all requests must hit the same process
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "wsgi:app"]
