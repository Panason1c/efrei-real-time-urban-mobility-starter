# Correspondance entre le cahier des charges et les livrables

Statut : ✅ fait et vérifié · 🟡 fait mais à finaliser · ⬜ à faire

## Exigences (§6)

| Exigence | Critère | Preuve | Statut |
|---|---|---|---|
| Couverture | ≥ 80 %, visible dans SonarQube | Environ 96 % dans SonarQube Cloud ; `--cov-fail-under=80` et seuils Vitest bloquants ([ci-cd.md](ci-cd.md)) | ✅ |
| Quality Gate | Passed, pipeline bloqué en cas d'échec | `sonar.qualitygate.wait=true`. Blocage observé (4 vulnérabilités), puis correction et Quality Gate validé | ✅ |
| Automatisation | Tests, analyse, build, publication, déploiement orchestrés | [.github/workflows/ci-cd.yml](../.github/workflows/ci-cd.yml) (GitHub Actions à la place de Jenkins) | 🟡 Le job de déploiement attend le VPS |
| Traçabilité | Images versionnées et reliées au commit | Tags `sha-<commit>` et labels OCI `revision` | ✅ |
| Déploiement distant | Kubernetes sur VPS ou cloud, accessible | Manifests validés sur un K3s de répétition ; procédure VPS dans [deploiement.md](deploiement.md) | ⬜ VPS |
| Sécurité | Aucun secret dans Git, les images ou les journaux | `.gitignore`, Secrets K8s générés, GitHub Secrets, conteneurs sans droits root | ✅ |
| Résilience | Erreurs, health checks, persistance, redémarrage maîtrisé | Tentatives multiples dans l'ETL, statut `partial`, `/api/health`, probes, PVC, `preStop: nodetool drain`, reconnexion à Cassandra. Redémarrages imprévus de K3s encaissés | ✅ |
| Cassandra | RF=3 sur 3 nœuds, tests ONE/QUORUM/ALL, pannes simulées | [cassandra.md](cassandra.md) et [journaux](../cassandra-tests/results/) | ✅ en local, ⬜ à rejouer sur le VPS |
| Kubernetes | Workloads déclaratifs, StatefulSet Cassandra, PVC, vérifications | [k8s/](../k8s/) et `deploy.sh` (`get pods,svc,pvc,ingress`) | ✅ |
| Monitoring | Prometheus collecte, Grafana affiche | [monitoring.md](monitoring.md) : cibles `up`, dashboard de 23 panneaux, alerte de panne Cassandra vérifiée | ✅ en local |
| Documentation | Architecture, configuration, pipeline, réplication, tests, déploiement | [README](../README.md) et [docs/](README.md) | ✅ |
| Reproductibilité | Un tiers peut rejouer les étapes | `docker compose up`, `deploy.sh`, `install.sh`, `run_scenarios.sh`, prérequis documentés | ✅ |

## Livrables (§7)

| Livrable | Où | Statut |
|---|---|---|
| Dépôt GitHub | https://github.com/Panason1c/efrei-real-time-urban-mobility-starter (branche `Arnaud`, à fusionner dans `dev`) | 🟡 Fusion dans `dev` |
| Pipeline (Jenkinsfile → workflow) | `.github/workflows/ci-cd.yml` et onglet Actions (exécutions vertes) | ✅ |
| Tests et SonarQube | `tests/`, `frontend/src/**/*.test.*`, projet SonarQube Cloud `Panason1c_efrei-real-time-urban-mobility-starter` | ✅ |
| Images Docker | Dockerfiles et https://hub.docker.com/u/panason1c (`mobility-etl`, `mobility-api`, `mobility-dashboard`) | ✅ |
| Déploiement Kubernetes | `k8s/`, plus la preuve sur le VPS (`kubectl get pods,svc,pvc`, URL) | ⬜ VPS |
| Cassandra | `k8s/cassandra.yaml`, `docs/cassandra.md`, `cassandra-tests/` | ✅ |
| Dashboard métier | `frontend/`, captures ou URL de démonstration | 🟡 Captures et URL après le VPS |
| Monitoring | `monitoring/`, captures du dashboard Grafana | 🟡 Captures |
| Documentation | `README.md`, `docs/` | ✅ |
| Vidéo de 10 min | Déroulé dans [video.md](video.md) | ⬜ |

## Reste à faire

1. **VPS** : installer K3s, lancer `deploy.sh` et `install.sh`, ajouter le secret `KUBECONFIG_B64` et la variable `DEPLOY_ENABLED=true`, puis faire un push pour vérifier le job `deploy`.
2. Rejouer `run_scenarios.sh` sur le VPS et ajouter les journaux.
3. Fusionner `Arnaud` dans `dev` : le pipeline déploie depuis `dev`.
4. Prendre les captures (dashboard métier, Grafana, run GitHub Actions, SonarQube, Docker Hub, `kubectl get pods`) et ajouter l'URL de démonstration dans le README.
5. Enregistrer la vidéo.
