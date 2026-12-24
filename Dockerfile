FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nodejs npm && rm -rf /var/lib/apt/lists/* \
 && npm install -g @anthropic-ai/claude-code && pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .
RUN useradd -m app && mkdir -p /data && chown -R app /app /data
USER app
ENV DATA_DIR=/data PATH=/app/.venv/bin:$PATH
# needs ANTHROPIC_API_KEY at run time; mount a volume at /data to keep generated guides
CMD uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'
