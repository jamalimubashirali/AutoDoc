# Base image
FROM python:3.11-slim

# Install system dependencies (needed for compiling some python packages and potentially git operations)
RUN apt-get update && apt-get install -y \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy pyproject.toml first to leverage Docker cache
COPY pyproject.toml .
COPY README.md .

# Create a dummy src structure so that pip install . succeeds before copying the whole codebase
# This optimizes Docker build caching
RUN mkdir -p src/autodoc && touch src/autodoc/__init__.py
RUN pip install --no-cache-dir .

# Copy the actual application code
COPY src ./src

# Expose the API port
EXPOSE 8000

# Set environment variables for production
ENV PYTHONUNBUFFERED=1

# Start the FastAPI server using Uvicorn
CMD ["uvicorn", "src.autodoc.main:app", "--host", "0.0.0.0", "--port", "8000"]
