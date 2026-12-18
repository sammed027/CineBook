FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5050

WORKDIR /app

# Install Python dependencies first for layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# Copy application files
COPY . .

# Prepare writable upload directory and dedicated non-root runtime user
RUN chmod +x /app/docker-entrypoint.sh \
 && useradd --create-home --shell /usr/sbin/nologin cinebook \
 && mkdir -p /app/static/uploads/posters /app/static/uploads/food \
 && chown -R cinebook:cinebook /app/static/uploads /app/docker-entrypoint.sh

EXPOSE 5050

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=4 \
  CMD python3 -c "import os, urllib.request; r = urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"5050\")}/health', timeout=4); assert r.status == 200"

ENTRYPOINT ["/app/docker-entrypoint.sh"]
