FROM python:3.13-slim

WORKDIR /app

COPY services/gateway/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY services/__init__.py services/__init__.py
COPY services/common services/common
COPY services/gateway services/gateway
COPY frontend frontend

CMD ["uvicorn", "services.gateway.main:app", "--host", "0.0.0.0", "--port", "8000"]
