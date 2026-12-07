FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg tzdata && rm -rf /var/lib/apt/lists/*
COPY receiver.py /app/receiver.py
WORKDIR /app
ENV PYTHONUNBUFFERED=1
CMD ["python", "receiver.py"]
