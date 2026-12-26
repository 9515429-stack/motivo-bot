FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt imageio-ffmpeg
COPY . .
ENV DB_PATH=/data/motivo.db OUTPUT_DIR=/data/output
CMD ["python", "main.py"]
