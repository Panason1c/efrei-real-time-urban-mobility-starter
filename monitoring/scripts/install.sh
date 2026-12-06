#!/usr/bin/env bash
# Installe la supervision (Prometheus + Grafana) sur le cluster courant. Idempotent.
set -euo pipefail
cd "$(dirname "$0")/../.."

kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -

# Identifiants Grafana : générés une fois, jamais versionnés.
if ! kubectl -n monitoring get secret grafana-admin >/dev/null 2>&1; then
  kubectl -n monitoring create secret generic grafana-admin \
    --from-literal=admin-user=admin \
    --from-literal=admin-password="$(head -c 24 /dev/urandom | base64 | tr -d '/+=')"
  echo "Secret grafana-admin créé (mot de passe : voir docs/monitoring.md pour le lire)"
fi

# 1) Chart (CRDs ServiceMonitor/PrometheusRule incluses), 2) ressources qui en dépendent
kubectl apply -f monitoring/kube-prometheus-stack.yaml
echo "Attente des CRDs de l'opérateur Prometheus..."
until kubectl get crd servicemonitors.monitoring.coreos.com prometheusrules.monitoring.coreos.com >/dev/null 2>&1; do
  sleep 5
done
kubectl apply -k monitoring/

kubectl -n monitoring rollout status deployment/kube-prometheus-stack-grafana --timeout=10m
kubectl -n monitoring rollout status deployment/kps-operator --timeout=10m
kubectl -n monitoring wait --for=condition=Ready pod -l app.kubernetes.io/name=prometheus --timeout=10m
kubectl -n monitoring get pods
echo "Grafana : http://<IP>/grafana/  (utilisateur admin)"
