# Image ETL — construite depuis la racine du dépôt :
#   docker build -f data_pipeline/Dockerfile -t <user>/mobility-etl:<tag> .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY data_pipeline/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt

COPY starter/ ./starter/
COPY data_pipeline/ ./data_pipeline/

RUN useradd --create-home --uid 10001 app
USER app

# Par défaut : boucle périodique. Le CronJob Kubernetes passe l'argument --once.
ENTRYPOINT ["python", "-m", "data_pipeline"]
