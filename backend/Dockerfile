FROM python:3.11-slim

# ===== Install system deps =====
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ===== Install Python deps =====
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ===== Copy source code =====
COPY backend ./backend
COPY db ./db

# ===== Environment =====
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# ===== Default command: run FastAPI =====
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
