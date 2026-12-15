FROM python:3.12-slim
WORKDIR /app
COPY worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY worker/ ./worker/
COPY db/ ./db/
WORKDIR /app/worker
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "app.main"]
