FROM mcr.microsoft.com/playwright/python:v1.48.0-noble
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && playwright install chromium
COPY . .
EXPOSE 8000
CMD ["python", "-m", "newsinshorts", "serve", "--host", "0.0.0.0"]
