FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
WORKDIR /app/backend
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH=/app/backend/.venv/bin:$PATH PYTHONUNBUFFERED=1 \
    HF_HOME=/models DATA_DIR=/data EXPERIMENTS_DIR=/app/experiments
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/ ./
COPY experiments/ /app/experiments/
RUN useradd --create-home app && mkdir -p /data /models && chown app /data /models
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
