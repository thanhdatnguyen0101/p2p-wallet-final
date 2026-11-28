FROM python:3.13-slim

WORKDIR /app

COPY services/notification_service/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY services/__init__.py services/__init__.py
COPY services/common services/common
COPY services/notification_service services/notification_service
COPY database/notification_service.sql database/

CMD ["uvicorn", "services.notification_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
