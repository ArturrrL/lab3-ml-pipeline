# syntax=docker/dockerfile:1
# Дві цілі (targets):
#   trainer — навчання запускається під час `docker run`, модель пишеться у змонтований /artifacts;
#   runtime — інференс-сервіс; модель береться з каталогу artifacts/ у build context.

# ================= Target: trainer =================
FROM python:3.10-slim AS trainer
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-train.txt .
RUN pip install --no-cache-dir -r requirements-train.txt

COPY src/ ./src/

# Датасет не вшивається в образ: каталог /data монтується з runner (і кешується actions/cache).
ENV DATA_DIR=/data \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Навчання запускається під час docker run, а не docker build
ENTRYPOINT ["python", "-m", "src.train"]
CMD ["--classes", "yes", "no", "up", "down", "--epochs", "10", \
     "--seed", "42", "--out", "/artifacts"]

# ================= Target: runtime =================
FROM python:3.10-slim AS runtime
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt

RUN useradd --create-home --uid 10001 appuser

COPY src/ ./src/
# Модель береться з каталогу artifacts/ (артефакт job train), а не з етапу trainer
COPY artifacts/ ./artifacts/

# ARG, що змінюються на кожен коміт, оголошені ПІСЛЯ важких шарів:
# інакше зміна GIT_COMMIT інвалідувала б кеш pip install.
ARG MODEL_VERSION=1.0.0
ARG GIT_COMMIT=unknown
ARG BUILD_DATE=unknown
LABEL org.opencontainers.image.title="kws-api" \
      org.opencontainers.image.description="Keyword spotting (Speech Commands) inference API" \
      org.opencontainers.image.version="${MODEL_VERSION}" \
      org.opencontainers.image.revision="${GIT_COMMIT}" \
      org.opencontainers.image.created="${BUILD_DATE}"

ENV MODEL_PATH=/app/artifacts/model.pt \
    PORT=8000 \
    LOG_LEVEL=INFO \
    MODEL_VERSION=${MODEL_VERSION} \
    GIT_COMMIT=${GIT_COMMIT} \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://localhost:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=4)"

# exec — щоб uvicorn став PID 1 і коректно отримував SIGTERM від docker stop
CMD ["sh", "-c", "exec uvicorn src.api:app --host 0.0.0.0 --port ${PORT} --log-level $(echo ${LOG_LEVEL} | tr A-Z a-z)"]
