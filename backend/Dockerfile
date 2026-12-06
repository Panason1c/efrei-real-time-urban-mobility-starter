# Image API — construite depuis la racine du dépôt :
#   docker build -f backend/Dockerfile -t <user>/mobility-api:<tag> .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dépendances verrouillées (versions + hashes), wheels uniquement : aucun script setup.py exécuté
COPY backend/requirements.lock /tmp/requirements.lock
RUN pip install --no-deps --require-hashes --only-binary :all: -r /tmp/requirements.lock \
 && rm /tmp/requirements.lock

# L'API réutilise uniquement la configuration et les règles du pipeline (sans Pandas).
COPY data_pipeline/__init__.py data_pipeline/config.py data_pipeline/rules.py ./data_pipeline/
COPY backend/ ./backend/

RUN useradd --create-home --uid 10001 app
USER app

ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION}
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
