FROM python:3.13-slim

WORKDIR /app

COPY services/user_service/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY services/__init__.py services/__init__.py
COPY services/common services/common
COPY services/user_service services/user_service
COPY database/user_service.sql database/

CMD ["uvicorn", "services.user_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
