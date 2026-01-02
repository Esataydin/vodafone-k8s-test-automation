FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY controller.py .
COPY tests/ tests/

EXPOSE 5000

ENV PYTHONUNBUFFERED=1
ENV CHROME_NODE_SERVICE=chrome-node-service
ENV CHROME_NODE_PORT=5001

HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:5000/health')"

CMD ["python", "controller.py"]
