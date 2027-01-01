FROM python:3.14-slim
WORKDIR /app
RUN pip install --no-cache-dir uv==0.13.15
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
COPY deployment ./deployment
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8000
CMD ["/app/.venv/bin/python", "deployment/run_local.py", "api"]
