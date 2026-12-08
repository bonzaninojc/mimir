FROM python:3.12-slim AS base
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml requirements.lock ./
COPY src ./src
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-cache-dir --no-deps . && useradd --uid 10001 --create-home mimir
COPY alembic.ini ./
COPY migrations ./migrations
USER mimir
EXPOSE 8000
CMD ["uvicorn", "mimir.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS test
USER root
COPY requirements-dev.lock ./
RUN pip install --no-cache-dir -r requirements-dev.lock
COPY tests ./tests
ENV PYTHONDONTWRITEBYTECODE=1
USER mimir
CMD ["pytest", "-p", "no:cacheprovider", "tests"]

FROM base AS runtime
