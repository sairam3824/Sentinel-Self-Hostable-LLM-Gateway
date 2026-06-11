FROM python:3.11-slim

WORKDIR /app

# System deps for sentence-transformers and faiss
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download the embedding model so first request isn't slow
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY gateway/ gateway/
COPY config/ config/

ENV PYTHONUNBUFFERED=1
ENV SENTINEL_CONFIG=/app/config/default.yaml

EXPOSE 8000
CMD ["uvicorn", "gateway.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
