FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 SAMPLE_DIR=/app/samples
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/src ./src
RUN uv sync --frozen --no-dev --no-editable
COPY backend/migrations ./migrations
COPY backend/migrations_v1 ./migrations_v1
COPY backend/alembic.ini backend/alembic-v1.ini ./
COPY evals/datasets/development/sample_catalogue.json ./
RUN mkdir -p /app/samples
COPY evals/legacy-v0.6/inputs/invoice.pdf /app/samples/invoice.pdf
COPY evals/legacy-v0.6/inputs/DEV-PRICE-A.json evals/legacy-v0.6/inputs/DEV-PRICE-B.json evals/legacy-v0.6/inputs/DEV-CHAIN-01.json /app/samples/
USER 10001
CMD ["python", "-m", "invoice_investigator.serve"]
