FROM python:3.13-slim

WORKDIR /app

COPY services/wallet_service/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY services/__init__.py services/__init__.py
COPY services/common services/common
COPY services/wallet_service services/wallet_service
COPY database/wallet_service.sql database/

CMD ["uvicorn", "services.wallet_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
