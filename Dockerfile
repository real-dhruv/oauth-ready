FROM python:3.12-slim
RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY . .
RUN useradd -m app && mkdir -p /data && chown -R app /app /data
USER app
ENV DATA_DIR=/data PATH=/app/.venv/bin:$PATH
# needs LLM_API_KEY at run time; mount a volume at /data to keep generated guides
CMD uvicorn app:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips '*'
