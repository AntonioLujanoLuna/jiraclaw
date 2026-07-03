FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/services/llm-gateway
WORKDIR /app
COPY services/llm-gateway/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY services/llm-gateway /app/services/llm-gateway
WORKDIR /app/services/llm-gateway
EXPOSE 8002
CMD ["uvicorn", "llm_gateway.main:app", "--host", "0.0.0.0", "--port", "8002"]

