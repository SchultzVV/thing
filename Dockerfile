# Moon v2 — Chain-of-Thought PDF → JSON + Quantum Oracle
# Base: Python 3.11-slim + Tesseract OCR
FROM python:3.11-slim

# System deps: Tesseract PT, Ghostscript (PDF render), build tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-por \
    ghostscript \
    libglib2.0-0 \
    libgl1 \
    poppler-utils \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip setuptools wheel \
 && pip install --no-cache-dir -r requirements.txt

# Copy project source
COPY . .

# Allow dataprep to be mounted at runtime (optional)
ENV MOON_DATAPREP_PATH=/dataprep
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Default: run tests to verify the image is healthy
CMD ["python", "-m", "pytest", "tests/", "-v", "--tb=short"]
