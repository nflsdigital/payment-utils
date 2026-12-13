# syntax=docker/dockerfile:1.7
# Stage 1: Build Dependencies
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends libzbar-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install the package with server and image dependencies
COPY pyproject.toml .
COPY src/ src/
COPY README.md LICENSE ./
RUN pip install --no-cache-dir --prefix=/install ".[server,image]"

# Stage 2: Final Container (Minimal)
FROM python:3.11-slim

# Runtime dependency for barcode scanning
RUN apt-get update && apt-get install -y --no-install-recommends libzbar0 \
    && rm -rf /var/lib/apt/lists/*

# Create a non-root user
RUN useradd -r -s /bin/false user

WORKDIR /app

# Copy only required dependencies from the builder stage
COPY --from=builder /install /usr/local

# Copy application code
COPY src/ src/
COPY pyproject.toml .

# Set proper ownership
RUN chown -R user:user /app

# Switch to non-root user
USER user

# Ensure real-time logs
ENV PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "payment_utils.main:app", "--host", "0.0.0.0", "--port", "8000"]
