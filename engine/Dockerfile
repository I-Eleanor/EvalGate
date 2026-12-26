FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY evalgate ./evalgate
RUN mkdir /journal && chown 10001 /journal
USER 10001
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "evalgate.api:app", "--host", "0.0.0.0", "--port", "8000"]
