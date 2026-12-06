#!/usr/bin/env bash
# Cluster K3s de RÉPÉTITION sur le poste (K3s dans un conteneur Docker).
# Ne remplace pas le déploiement sur VPS exigé par le cahier des charges.
#   ./k8s/scripts/local-cluster.sh up     # crée le cluster, kubeconfig dans ./.kube/k3s-local.yaml
#   ./k8s/scripts/local-cluster.sh down   # supprime le cluster et ses volumes
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash (Windows) : ne pas convertir les chemins Linux
cd "$(dirname "$0")/../.."
NAME=k3s-mobility
IMAGE=rancher/k3s:v1.36.6-k3s1
KUBECONFIG_OUT=.kube/k3s-local.yaml

case "${1:-up}" in
  up)
    docker volume create "$NAME-data" >/dev/null
    docker run -d --name "$NAME" --privileged --restart unless-stopped \
      -p 6443:6443 -p 80:80 \
      -v "$NAME-data:/var/lib/rancher/k3s" \
      "$IMAGE" server --tls-san 127.0.0.1 --disable metrics-server
    echo "Attente de l'API Kubernetes..."
    until docker exec "$NAME" kubectl get nodes >/dev/null 2>&1; do sleep 3; done
    mkdir -p .kube
    docker exec "$NAME" cat /etc/rancher/k3s/k3s.yaml > "$KUBECONFIG_OUT"
    echo "OK. export KUBECONFIG=$PWD/$KUBECONFIG_OUT"
    ;;
  down)
    docker rm -f "$NAME" >/dev/null 2>&1 || true
    docker volume rm "$NAME-data" >/dev/null 2>&1 || true
    ;;
  *) echo "usage: $0 up|down"; exit 1 ;;
esac
