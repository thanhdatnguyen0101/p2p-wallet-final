FROM python:3.13-slim

WORKDIR /app

COPY mo_rong/contact_service/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY services/__init__.py services/__init__.py
COPY services/common services/common
COPY mo_rong/__init__.py mo_rong/__init__.py
COPY mo_rong/contact_service mo_rong/contact_service

CMD ["uvicorn", "mo_rong.contact_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
