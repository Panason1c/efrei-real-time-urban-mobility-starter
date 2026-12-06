# Kubernetes (K3s)

Les manifests sont regroupés avec kustomize et s'appliquent en une commande : `kubectl apply -k k8s/`. Tout est déployé dans le namespace `mobility`.

| Fichier | Ressources |
|---|---|
| `namespace.yaml` | Namespace `mobility` |
| `configmap.yaml` | ConfigMap `mobility-config` : configuration non sensible |
| `secret.example.yaml` | **Modèle** du Secret `mobility-secrets`. Il n'est jamais appliqué ; le vrai Secret est créé par `deploy.sh` |
| `postgres.yaml` | StatefulSet PostgreSQL (1 réplica, PVC de 2 Gi) et Service headless |
| `cassandra.yaml` | **StatefulSet Cassandra à 3 réplicas** (un PVC de 3 Gi par pod), Service headless, PodDisruptionBudget, Job `cassandra-init` qui crée le keyspace en RF=3 |
| `api.yaml` | Deployment `mobility-api` (2 réplicas) et Service. Readiness sur `/api/health`, liveness TCP |
| `dashboard.yaml` | Deployment `mobility-dashboard` (2 réplicas, nginx) et Service |
| `etl-cronjob.yaml` | CronJob `mobility-etl`, toutes les 5 min, sans exécution concurrente |
| `ingress.yaml` | Ingress Traefik : `/` vers le dashboard ; `/api`, `/docs` et `/openapi.json` vers l'API |
| `kustomization.yaml` | Liste des ressources et version des images (`sha-<commit>`) |

Les scripts :
- `scripts/deploy.sh` fait un déploiement complet, idempotent. Il crée le Secret s'il n'existe pas.
- `scripts/local-cluster.sh` lance un cluster K3s de répétition dans Docker.

La procédure complète (VPS, mise à jour, retour arrière, vérifications) est dans [docs/deploiement.md](../docs/deploiement.md).
