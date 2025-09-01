FROM python:3.11-slim

# Set workdir
WORKDIR /app

# Install system deps (บางทีไม่ต้องก็ได้ แต่ใส่ไว้เผื่อ)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps
COPY extract/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy extraction code
COPY extract ./extract

