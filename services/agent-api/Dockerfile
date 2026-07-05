FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/services/agent-api:/app/packages/shared-schemas/src
WORKDIR /app
COPY services/agent-api/requirements.txt /tmp/requirements.txt
COPY packages/shared-schemas /app/packages/shared-schemas
COPY packages/platform-core /app/packages/platform-core
RUN pip install --no-cache-dir -r /tmp/requirements.txt /app/packages/shared-schemas /app/packages/platform-core
COPY services/agent-api /app/services/agent-api
WORKDIR /app/services/agent-api
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn agent_api.main:app --host 0.0.0.0 --port 8000"]
