# The API. The models and the search index are built into the image, so it starts quickly.
FROM python:3.13-slim AS models
# Makes the small reranker. The tool for this (onnx) does not go into the final image.
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -c requirements.txt onnxruntime onnx tokenizers huggingface-hub numpy
COPY app/embeddings/onnx_model.py app/embeddings/
RUN python app/embeddings/onnx_model.py && rm resources/models/ms-marco-*/onnx/model.onnx

FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 MALLOC_ARENA_MAX=2

RUN useradd --create-home app && mkdir -p /app/data /app/logs && chown -R app /app
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

USER app
COPY --chown=app --from=models /app/resources/models resources/models

COPY --chown=app . .
RUN chmod +x entrypoint.sh && python -m app.ingestion.ingest

ENV DATABASE_URL=sqlite:////app/data/app_auth.db AUDIT_LOG_PATH=/app/logs/security_audit.log
EXPOSE 8000
ENTRYPOINT ["/app/entrypoint.sh"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
