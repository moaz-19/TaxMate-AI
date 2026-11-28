FROM python:3.11-slim

# Create non-root user required by Hugging Face Spaces
RUN useradd -m -u 1000 user

WORKDIR /app

# Install minimal system libs for Pillow / Matplotlib / pypdfium2
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=user:user . /app

# Writable directory for SQLite WAL DB and receipt vault
RUN mkdir -p /app/data/receipts && chown -R user:user /app/data

USER user
ENV HOME=/home/user \
    PATH="/home/user/.local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PORT=10000

EXPOSE 10000

CMD ["sh", "-c", "gunicorn --workers ${WEB_CONCURRENCY:-1} --threads 4 --timeout 120 --bind 0.0.0.0:${PORT:-10000} wsgi:app"]
