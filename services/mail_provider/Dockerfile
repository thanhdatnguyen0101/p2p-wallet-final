FROM python:3.13-slim

WORKDIR /app

COPY services/mail_provider/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY services/__init__.py services/__init__.py
COPY services/common services/common
COPY services/mail_provider services/mail_provider

CMD ["uvicorn", "services.mail_provider.main:app", "--host", "0.0.0.0", "--port", "8000"]
