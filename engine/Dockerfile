FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY evalgate ./evalgate
RUN mkdir /journal && chown 10001 /journal
USER 10001
EXPOSE 8000
CMD ["/app/.venv/bin/uvicorn", "evalgate.api:app", "--host", "0.0.0.0", "--port", "8000"]
