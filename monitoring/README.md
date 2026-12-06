# Monitoring : Prometheus et Grafana

| Fichier | Rôle |
|---|---|
| `kube-prometheus-stack.yaml` | Installe Prometheus, Grafana, kube-state-metrics et node-exporter (HelmChart K3s) |
| `mobility-monitoring.yaml` | ServiceMonitor de l'API, règles d'alerte, Ingress `/grafana` |
| `dashboards/mobility-supervision.json` | Dashboard de supervision technique (23 panneaux) |
| `scripts/install.sh` | Installation idempotente, avec création du Secret des identifiants Grafana |

Installation : `./monitoring/scripts/install.sh`. Les explications, les accès et les alertes sont décrits dans [docs/monitoring.md](../docs/monitoring.md).
