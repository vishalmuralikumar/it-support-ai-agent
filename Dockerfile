FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /uvx /bin/

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_NO_DEV=1

WORKDIR /app

# Resolve dependencies before copying frequently changing source files.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project

COPY src/ ./src/
COPY data/knowledge/ ./knowledge/
RUN uv sync --locked \
    && useradd --system --uid 10001 --create-home app \
    && mkdir -p /app/data \
    && chown app:app /app/data

ENV PATH="/app/.venv/bin:$PATH" \
    KNOWLEDGE_DIR=/app/knowledge \
    OLLAMA_BASE_URL=http://ollama:11434 \
    OLLAMA_CHAT_MODEL=qwen3.5:9b \
    OLLAMA_EMBEDDING_MODEL=nomic-embed-text \
    OLLAMA_KEEP_ALIVE=30m \
    OLLAMA_NUM_CTX=4096 \
    OLLAMA_NUM_PREDICT=256

USER app
EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8001/ready', timeout=3)" || exit 1

CMD ["uvicorn", "ai_agent.api:app", "--host", "0.0.0.0", "--port", "8001"]
