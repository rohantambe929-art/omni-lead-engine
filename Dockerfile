FROM python:3.11-slim

WORKDIR /app

# OS deps for selenium + headless chrome if you switch to it
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Default: dry-run so a `docker run` doesn't surprise you
ENV PYTHONUNBUFFERED=1
CMD ["python", "run_daily.py", "--dry-run"]
