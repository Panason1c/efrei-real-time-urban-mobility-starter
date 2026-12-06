#!/usr/bin/env bash
# Déploiement complet sur le cluster courant (kubectl configuré) : idempotent.
#   ./k8s/scripts/deploy.sh            # tags de k8s/kustomization.yaml
#   TAG=sha-abc1234 ./k8s/scripts/deploy.sh   # force une version publiée
set -euo pipefail
cd "$(dirname "$0")/../.."
NS=mobility

kubectl apply -f k8s/namespace.yaml

# Secret créé une seule fois, jamais versionné (mot de passe aléatoire).
if ! kubectl -n "$NS" get secret mobility-secrets >/dev/null 2>&1; then
  echo "Création du Secret mobility-secrets"
  kubectl -n "$NS" create secret generic mobility-secrets \
    --from-literal=POSTGRES_PASSWORD="$(head -c 24 /dev/urandom | base64 | tr -d '/+=')"
fi

kubectl apply -k k8s/

if [ -n "${TAG:-}" ]; then
  for c in api dashboard; do
    kubectl -n "$NS" set image "deployment/mobility-$c" "$c=panason1c/mobility-$c:$TAG"
  done
  kubectl -n "$NS" set image cronjob/mobility-etl "etl=panason1c/mobility-etl:$TAG"
fi

echo "Attente de Cassandra (3 nœuds, démarrage séquentiel : plusieurs minutes)..."
kubectl -n "$NS" rollout status statefulset/cassandra --timeout=15m
kubectl -n "$NS" rollout status statefulset/postgres --timeout=5m
kubectl -n "$NS" wait --for=condition=complete job/cassandra-init --timeout=5m || true
kubectl -n "$NS" rollout status deployment/mobility-api --timeout=5m
kubectl -n "$NS" rollout status deployment/mobility-dashboard --timeout=5m

# Première collecte immédiate (sinon : prochaine exécution du CronJob)
kubectl -n "$NS" create job "etl-manual-$(date +%s)" --from=cronjob/mobility-etl

kubectl -n "$NS" get pods,svc,pvc,ingress -o wide
