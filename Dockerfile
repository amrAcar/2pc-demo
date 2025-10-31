FROM python:3.11-slim

WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the entire project
COPY . .

# Set PYTHONPATH so imports work
ENV PYTHONPATH=/app

# Default command (will be overridden in docker-compose)
CMD ["python", "coordinator/main.py"]