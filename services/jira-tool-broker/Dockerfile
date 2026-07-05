FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/services/jira-tool-broker:/app/packages/shared-schemas/src
WORKDIR /app
COPY services/jira-tool-broker/requirements.txt /tmp/requirements.txt
COPY packages/shared-schemas /app/packages/shared-schemas
COPY packages/platform-core /app/packages/platform-core
RUN pip install --no-cache-dir -r /tmp/requirements.txt /app/packages/shared-schemas /app/packages/platform-core
COPY services/jira-tool-broker /app/services/jira-tool-broker
WORKDIR /app/services/jira-tool-broker
EXPOSE 8001
CMD ["uvicorn", "jira_tool_broker.main:app", "--host", "0.0.0.0", "--port", "8001"]
