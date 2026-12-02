FROM python:3.12-slim

WORKDIR /app
COPY license_server/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY license_server/ ./license_server/

EXPOSE 10000
CMD ["sh", "-c", "uvicorn license_server.app:app --host 0.0.0.0 --port ${PORT:-10000}"]
