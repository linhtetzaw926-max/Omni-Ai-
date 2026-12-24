FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY omni_local_server.py .
COPY omni_ai_premium.html .
COPY admin_board.html .
COPY manifest.json sw.js icon-192.png icon-512.png icon-maskable-512.png .

EXPOSE 8000

CMD ["python", "omni_local_server.py"]
