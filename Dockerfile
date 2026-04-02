# Base image
FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    git \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy pyproject.toml first to leverage Docker cache
COPY pyproject.toml .
COPY README.md .

# Create placeholder src structure with __version__ so the installed egg is valid
RUN mkdir -p src/autodoc && \
    echo '__version__ = "0.1.0"' > src/autodoc/__init__.py

RUN pip install --no-cache-dir .

# Copy the actual application source (overwrites the placeholder __init__.py)
COPY src ./src

# Expose the API port
EXPOSE 8000

# PYTHONPATH ensures our src/autodoc is found BEFORE any site-packages 'autodoc'
# (e.g. Sphinx's autodoc extension) which would shadow our package.
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

# autodoc.main:app — correct because package is installed from src/
CMD ["uvicorn", "autodoc.main:app", "--host", "0.0.0.0", "--port", "8000"]
