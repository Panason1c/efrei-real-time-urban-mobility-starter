# Image ETL — construite depuis la racine du dépôt :
#   docker build -f data_pipeline/Dockerfile -t <user>/mobility-etl:<tag> .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dépendances verrouillées (versions + hashes), wheels uniquement : aucun script setup.py exécuté
COPY data_pipeline/requirements.lock /tmp/requirements.lock
RUN pip install --no-deps --require-hashes --only-binary :all: -r /tmp/requirements.lock \
 && rm /tmp/requirements.lock

COPY starter/ ./starter/
COPY data_pipeline/ ./data_pipeline/

RUN useradd --create-home --uid 10001 app
USER app

# Par défaut : boucle périodique. Le CronJob Kubernetes passe l'argument --once.
ENTRYPOINT ["python", "-m", "data_pipeline"]
