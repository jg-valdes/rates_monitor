FROM python:3.14-slim

# Install uv (fast Python package manager)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# tesseract reads the CUB table, which Sinduscon publishes as an image
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies (cached layer — only rebuilds when lock file changes)
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev
# Keep `uv run` from adding the dev dependencies at build time or on every start
ENV UV_NO_SYNC=1

# Copy source code
COPY . .

# Collect static files (no-op today since assets are CDN-only)
RUN uv run manage.py collectstatic --noinput

# Persistent data directory (overridden by DATA_DIR env var → Docker volume)
RUN mkdir -p /app/data

RUN chmod +x /app/deploy/entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["/app/deploy/entrypoint.sh"]
