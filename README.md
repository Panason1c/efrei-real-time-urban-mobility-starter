# Real-Time Urban Mobility Intelligence

[![CI/CD](https://github.com/Panason1c/efrei-real-time-urban-mobility-starter/actions/workflows/ci-cd.yml/badge.svg?branch=Arnaud)](https://github.com/Panason1c/efrei-real-time-urban-mobility-starter/actions/workflows/ci-cd.yml)

**EFREI · Master 2 DE2 · Intégration continue et déploiement continu · Projet individuel**

C'est une plateforme de supervision de la flotte de vélos électriques Dott à Paris. Elle **collecte** toutes les 5 minutes l'état des véhicules (flux GBFS) et la météo (Open-Meteo), puis les **nettoie** avec Pandas. Elle les **stocke** dans PostgreSQL (état courant) et dans Cassandra (historique, RF=3), les **expose** via une API FastAPI et les **affiche** dans un dashboard React. Toute la chaîne est **industrialisée** : tests, SonarQube, images Docker Hub, déploiement Kubernetes et supervision Prometheus/Grafana.

> Ce dépôt part du [starter kit EFREI](https://github.com/Santoudllo/efrei-real-time-urban-mobility-starter), dont je réutilise les clients API `starter/api/` (voir [Code réutilisé](#code-réutilisé)).

---

## Sommaire

1. [Architecture](#architecture)
2. [Choix technologiques](#choix-technologiques)
3. [Organisation du dépôt](#organisation-du-dépôt)
4. [Installation et lancement](#installation-et-lancement)
5. [Variables d'environnement](#variables-denvironnement)
6. [Tests, couverture et Quality Gate](#tests-couverture-et-quality-gate)
7. [Pipeline CI/CD](#pipeline-cicd)
8. [Images Docker Hub](#images-docker-hub)
9. [Déploiement Kubernetes](#déploiement-kubernetes)
10. [Cassandra : réplication et cohérence](#cassandra--réplication-et-cohérence)
11. [Supervision](#supervision)
12. [Sécurité](#sécurité)
13. [Code réutilisé](#code-réutilisé)

---

## Architecture

```mermaid
flowchart LR
  subgraph Sources
    DOTT[Dott GBFS<br/>free_bike_status]
    METEO[Open-Meteo]
  end
  subgraph K8s["Cluster Kubernetes (K3s) — namespace mobility"]
    ETL["CronJob ETL<br/>*/5 min · Pandas"]
    PG[("PostgreSQL<br/>StatefulSet ×1<br/>état courant + KPI")]
    CASS[("Cassandra<br/>StatefulSet ×3 · RF=3<br/>historique")]
    API["API FastAPI<br/>Deployment ×2"]
    WEB["Dashboard React<br/>nginx · Deployment ×2"]
    ING{{"Ingress Traefik"}}
  end
  subgraph Supervision["namespace monitoring"]
    PROM[Prometheus] --> GRAF[Grafana]
  end
  DOTT --> ETL
  METEO --> ETL
  ETL -->|upsert transactionnel| PG
  ETL -->|LOCAL_QUORUM| CASS
  API --> PG
  API -->|historique véhicule| CASS
  ING -->|/| WEB
  ING -->|/api, /docs| API
  ING -->|/grafana| GRAF
  PROM -. /metrics, kube-state-metrics .-> API
  USER((Utilisateur)) --> ING
```

```mermaid
flowchart LR
  A[git push] --> B[Tests Python + React<br/>couverture ≥ 80 %] --> C[SonarQube Cloud<br/>Quality Gate bloquant]
  C --> D[Build 3 images] --> E[Docker Hub<br/>tag sha-commit] --> F[Pull + exécution<br/>sur runner vierge] --> G[kubectl set image<br/>rollout status] --> H[Vérification<br/>pods + /api/health]
```

**Flux de données :**
1. Le CronJob ETL récupère environ 5 300 véhicules et la météo, puis valide et normalise les données.
2. Il écrit l'état courant dans PostgreSQL, en une seule transaction, et un snapshot horodaté dans Cassandra.
3. L'API lit PostgreSQL pour les KPI, les statistiques et la carte, et Cassandra pour l'historique d'un véhicule.
4. Le dashboard n'appelle que l'API.

| Stockage | Rôle | Justification |
|---|---|---|
| **PostgreSQL** | `vehicles_current` (dernier snapshot), `kpi_history`, `weather_observations`, `vehicle_types`, `ingestion_runs` | Le dashboard a besoin de requêtes relationnelles : filtres combinés, agrégats `GROUP BY`, distributions |
| **Cassandra** | `vehicle_snapshots_by_vehicle` (partition par véhicule), `vehicle_snapshots_by_hour` (partition par heure), TTL de 30 jours | Séries temporelles à fort volume d'écriture (environ 3 millions de lignes par jour), haute disponibilité grâce à la réplication |

Il n'y a pas de réplication entre les deux bases. C'est le pipeline qui alimente les deux : PostgreSQL d'abord, et cette écriture est bloquante. Cassandra ensuite : un échec y donne une collecte `partial`, sans bloquer l'état courant. Le détail est dans [data_pipeline/README.md](data_pipeline/README.md).

## Choix technologiques

| Domaine | Choix | Pourquoi |
|---|---|---|
| ETL | Python 3.12, Pandas, requests | Imposé. J'ajoute des tentatives multiples avec backoff, et des rapports de qualité des données enregistrés à chaque collecte |
| API | FastAPI, psycopg 3 (pool), cassandra-driver | Documentation OpenAPI automatique, validation Pydantic, métriques Prometheus |
| Dashboard | **React 19** (option JavaScript), Vite, Recharts, React Leaflet | Carte en canvas capable d'afficher environ 5 000 points, build statique servi par nginx |
| CI/CD | **GitHub Actions**, à la place de Jenkins (autorisé) | Rien à héberger ni à sécuriser, runners neufs à chaque exécution, secrets gérés par GitHub. Correspondance étape par étape dans [docs/ci-cd.md](docs/ci-cd.md) |
| Qualité | SonarQube Cloud, ruff, pytest-cov, Vitest | Analyse liée au dépôt GitHub, Quality Gate bloquant |
| Orchestration | **K3s** | Distribution Kubernetes légère, adaptée à un VPS. Fournit d'office Traefik (Ingress) et `local-path` (stockage persistant) |
| Supervision | kube-prometheus-stack | Prometheus, Grafana, kube-state-metrics et node-exporter en un seul chart |

## Organisation du dépôt

```text
data_pipeline/     ETL : extract (clients du starter + retries), transform, rules, load_postgres, load_cassandra, sql/
backend/app/       API FastAPI : main (routes, métriques), repository (SQL/CQL), filters, schemas, db
frontend/          Dashboard React : src/components (KPI, graphiques, carte, tableau, filtres), nginx.conf.template
starter/api/       Clients Dott GBFS / Open-Meteo fournis par le starter kit
tests/             Tests pytest (ETL, règles métier, API, repository, pipeline)
k8s/               Manifests Kubernetes (kustomize) et scripts deploy.sh / local-cluster.sh
monitoring/        kube-prometheus-stack (HelmChart K3s), ServiceMonitor, alertes, dashboard Grafana
cassandra-tests/   Script des 5 scénarios de cohérence et journaux d'exécution
docs/              ci-cd.md, deploiement.md, cassandra.md, monitoring.md, livrables.md, video.md
.github/workflows/ ci-cd.yml
docker-compose.yml Stack de développement local
```

Chaque dossier contient un README détaillé : [data_pipeline](data_pipeline/README.md), [backend](backend/README.md), [frontend](frontend/README.md), [k8s](k8s/README.md), [monitoring](monitoring/README.md).

## Installation et lancement

**Prérequis :**
- Git, Docker avec Docker Compose ;
- Python 3.12 et Node 24, uniquement pour développer hors conteneurs ;
- `kubectl` pour Kubernetes.

### En local avec Docker Compose (le plus rapide)

```bash
git clone https://github.com/Panason1c/efrei-real-time-urban-mobility-starter.git
cd efrei-real-time-urban-mobility-starter && git checkout Arnaud
cp .env.example .env            # renseigner POSTGRES_PASSWORD
docker compose up -d --build    # postgres, cassandra, etl, api, dashboard
```

| URL | Service |
|---|---|
| http://localhost:8080 | Dashboard métier |
| http://localhost:8000/docs | API (Swagger) |
| http://localhost:8000/metrics | Métriques Prometheus de l'API |

La première collecte a lieu au démarrage de l'ETL, puis toutes les 5 minutes.

### Développement hors conteneurs

```bash
python -m venv .venv && . .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
docker compose up -d postgres cassandra
python -m data_pipeline --once                    # une collecte
uvicorn backend.app.main:app --reload             # API sur :8000
cd frontend && npm install && npm run dev         # dashboard sur :5173 (proxy /api)
```

### Kubernetes

Voir la section [Déploiement Kubernetes](#déploiement-kubernetes).

## Variables d'environnement

Le modèle est [.env.example](.env.example). En local, les valeurs viennent du fichier `.env`, qui est ignoré par Git. Sur Kubernetes, elles viennent de la ConfigMap `mobility-config` et du Secret `mobility-secrets`.

| Variable | Utilisée par | Défaut | Rôle |
|---|---|---|---|
| `POSTGRES_HOST` / `PORT` / `DB` / `USER` | ETL, API | `localhost` / `5432` / `mobility` / `mobility` | Connexion PostgreSQL |
| `POSTGRES_PASSWORD` | ETL, API, PostgreSQL | **aucun** | **Secret** |
| `CASSANDRA_ENABLED` | ETL, API | `true` | Active l'historisation et l'historique |
| `CASSANDRA_HOSTS` / `PORT` / `KEYSPACE` / `LOCAL_DC` | ETL, API | `localhost` / `9042` / `mobility` / `datacenter1` | Connexion Cassandra |
| `CASSANDRA_REPLICATION` | ETL | `SimpleStrategy` RF=1 (dev) | Réplication si le keyspace n'existe pas. Sur K8s : `NetworkTopologyStrategy`, RF=3 |
| `CASSANDRA_WRITE_CONSISTENCY` / `CASSANDRA_READ_CONSISTENCY` | ETL / API | `LOCAL_QUORUM` | Niveaux de cohérence |
| `CASSANDRA_TTL_SECONDS` | ETL | `2592000` (30 jours) | Durée de conservation de l'historique |
| `CASSANDRA_USERNAME` / `PASSWORD` | ETL, API | vide | Authentification Cassandra, optionnelle |
| `ETL_INTERVAL_SECONDS` | ETL (mode boucle) | `300` | Période de collecte |
| `HTTP_RETRIES` / `HTTP_BACKOFF_SECONDS` | ETL | `3` / `2` | Tentatives en cas d'échec d'appel aux API sources |
| `WEATHER_LATITUDE` / `LONGITUDE` | ETL | Paris | Point de mesure météo |
| `CORS_ORIGINS` | API | `*` | Origines autorisées |
| `APP_VERSION` | API | `dev` | Version affichée dans `/docs`, fixée par la CI |
| `API_UPSTREAM` | Dashboard (nginx) | `api:8000` | Cible du relais `/api` |

## Tests, couverture et Quality Gate

```bash
pytest                                  # 93 tests Python, rapport coverage.xml
cd frontend && npm run test:coverage    # 37 tests Vitest, rapport lcov
ruff check .                            # lint
```

| Périmètre | Ce qui est testé | Couverture |
|---|---|---|
| ETL | Transformations (doublons, coordonnées, batterie, autonomie, dates, météo), règles métier (seuils 20 et 40 %, disponibilité), tentatives multiples, chargements PostgreSQL et Cassandra simulés, statuts `success`/`partial`/`failed` | ≈ 97 % |
| API | Chaque endpoint, les filtres, les erreurs 422/404/503, `/metrics`, la construction des requêtes SQL, la reconnexion paresseuse à Cassandra | ≈ 99 % |
| Dashboard | KPI, filtres (dont « Batterie < 20 % »), graphiques, carte, tableau, en-tête, actualisation automatique, erreurs de l'API | 100 % |
| **Total** (SonarQube) | | **≈ 96 %** |

- **Seuils bloquants** : 80 % de couverture, imposés par `pytest --cov-fail-under=80`, par les `thresholds` de Vitest et par le Quality Gate SonarQube (« Sonar way » : couverture du nouveau code ≥ 80 %, duplication ≤ 3 %, notes A).
- **Blocage vérifié** : le premier Quality Gate a échoué à cause de 4 vulnérabilités dans les Dockerfiles, et le pipeline s'est arrêté avant le build. Après correction (dépendances figées avec leurs hashes, installation de paquets précompilés uniquement), il est passé.
- **Exclusions de couverture**, justifiées dans [docs/ci-cd.md](docs/ci-cd.md#périmètre-de-couverture) : la démo du starter (`starter/main.py`), les points d'entrée qui ne font que brancher les connexions réelles (`data_pipeline/__main__.py`, `backend/app/db.py`, `frontend/src/main.jsx`) et les fixtures de test.

## Pipeline CI/CD

Le pipeline est défini dans [.github/workflows/ci-cd.yml](.github/workflows/ci-cd.yml) et documenté dans [docs/ci-cd.md](docs/ci-cd.md).

| Étape (cahier des charges) | Job |
|---|---|
| Checkout et préparation | Dans chaque job (`setup-python` et `setup-node` avec cache) |
| Tests et couverture | `test-python`, `test-frontend` |
| Analyse qualité et Quality Gate | `sonar` (`sonar.qualitygate.wait=true` : un échec bloque la suite) |
| Build Docker et publication | `build-push` (matrice etl / api / dashboard) |
| Contrôle des images publiées | `verify-images` (pull et exécution sur un runner vierge) |
| Déploiement et vérification | `deploy` (`kubectl set image` sur le tag du commit, `rollout status`, `get pods,svc,pvc`, `curl /api/health`) |

**Credentials requis**, à configurer dans GitHub → *Settings → Secrets and variables → Actions*. Leurs valeurs ne sont jamais dans le dépôt.

| Type | Nom | Usage |
|---|---|---|
| Secret | `DOCKERHUB_TOKEN` | Push sur Docker Hub (token *Read & Write*) |
| Secret | `SONAR_TOKEN` | Analyse SonarQube Cloud |
| Secret | `KUBECONFIG_B64` | Accès au cluster du VPS (kubeconfig en base64) |
| Variable | `DOCKERHUB_USERNAME`, `SONAR_ORGANIZATION`, `SONAR_PROJECT_KEY` | Identifiants non secrets |
| Variable | `DEPLOY_ENABLED` (`true`), `DEPLOY_RUNNER` (optionnel) | Activation du déploiement |

## Images Docker Hub

| Image | Lien | Contenu |
|---|---|---|
| `panason1c/mobility-etl` | https://hub.docker.com/r/panason1c/mobility-etl | Python 3.12-slim, utilisateur non-root, dépendances figées avec leurs hashes |
| `panason1c/mobility-api` | https://hub.docker.com/r/panason1c/mobility-api | Idem, avec un healthcheck HTTP |
| `panason1c/mobility-dashboard` | https://hub.docker.com/r/panason1c/mobility-dashboard | Build Node, puis nginx non-root sur le port 8080 |

Tags : `sha-<commit>` (immuable, celui que le déploiement utilise), `<branche>`, `latest` sur `main`, et `X.Y.Z` pour un tag git `vX.Y.Z`. Les labels OCI `revision` et `source` relient chaque image à son commit.

## Déploiement Kubernetes

Les manifests sont dans [k8s/](k8s/) ; la procédure complète, avec la mise à jour et le **rollback**, est dans [docs/deploiement.md](docs/deploiement.md).

| Composant | Objet Kubernetes |
|---|---|
| API, dashboard | **Deployment** à 2 réplicas, RollingUpdate `maxUnavailable: 0`, probes, requests/limits, `revisionHistoryLimit: 10` |
| PostgreSQL | **StatefulSet** à 1 réplica avec PVC |
| Cassandra | **StatefulSet** à 3 réplicas, un PVC par pod, Service headless, PodDisruptionBudget |
| ETL | **CronJob** toutes les 5 min, `concurrencyPolicy: Forbid` |
| Configuration | **ConfigMap** `mobility-config` et **Secret** `mobility-secrets`, créé par le script et jamais versionné |
| Exposition | **Services** ClusterIP et **Ingress** Traefik : `/`, `/api`, `/docs`, `/grafana` |

```bash
export KUBECONFIG=...                 # cluster K3s (VPS)
./k8s/scripts/deploy.sh               # déploiement complet, idempotent
./monitoring/scripts/install.sh       # Prometheus + Grafana
kubectl -n mobility rollout undo deployment/mobility-api   # rollback
```

**État actuel :** j'ai validé la plateforme complète sur un cluster K3s de répétition, en local : 3 nœuds Cassandra `UN`, l'application accessible via l'Ingress, une mise à jour progressive sans coupure, puis un `rollout undo` aller-retour. **Le déploiement sur le VPS reste à faire.** URL de démonstration : *à compléter après le déploiement sur le VPS*.

## Cassandra : réplication et cohérence

Le détail est dans [docs/cassandra.md](docs/cassandra.md). Le script [cassandra-tests/run_scenarios.sh](cassandra-tests/run_scenarios.sh) rejoue les tests, et ses journaux d'exécution sont dans [cassandra-tests/results/](cassandra-tests/results/).

- Keyspace `mobility` : `NetworkTopologyStrategy {'datacenter1': 3}`. `nodetool status` affiche 3 nœuds `UN` qui possèdent chacun 100 % des données (effective), et `getendpoints` renvoie 3 réplicas par clé.

| Scénario | ONE | QUORUM | ALL |
|---|---|---|---|
| 1. Cluster sain | ✅ | ✅ | ✅ |
| 2. Un nœud en panne | ✅ | ✅ | ❌ Unavailable (2 sur 3) |
| 3. Retour du nœud | Données présentes (hinted handoff), `repair`, lecture en ALL ✅ | | |
| 4. Deux nœuds en panne | ✅ | ❌ (1 sur 2 requis) | ❌ |
| 5. Cohérence | Lecture ONE sur un réplica isolé → **valeur périmée** ; lecture QUORUM → dernière valeur ; écriture puis lecture QUORUM (2 + 2 > 3) → cohérent ; `repair` → convergence | | |

## Supervision

Le détail est dans [docs/monitoring.md](docs/monitoring.md). **Prometheus** collecte les métriques de l'API (HTTP, âge de la dernière collecte, joignabilité des bases), de kube-state-metrics, de cAdvisor et de node-exporter. **Grafana** est accessible sur `/grafana`, avec un dashboard « Supervision technique » de 23 panneaux. Il signale :
- un **pod indisponible** ;
- une **instance Cassandra non prête** (sur 3) ;
- une **dégradation des ressources** : mémoire rapportée à la limite, redémarrages, disque.

Il contient aussi la latence et les erreurs de l'API, et l'état du pipeline. **8 alertes** sont définies, et une panne Cassandra simulée est bien détectée.

Le **dashboard métier** (React) répond à la question « où sont les vélos à recharger ? ». La **supervision technique** (Grafana) répond à « la plateforme fonctionne-t-elle ? ».

## Sécurité

- **Aucun secret dans Git, dans les images ni dans les journaux.** Les fichiers `.env`, kubeconfig et `coverage` sont ignorés. Les secrets Kubernetes sont générés par script, et ceux de la CI sont dans GitHub Secrets.
- Les conteneurs tournent **sans droits root**, avec `allowPrivilegeEscalation: false`, et ont des limites de ressources.
- Les dépendances Python sont **figées avec leurs hashes** et installées uniquement sous forme de paquets précompilés (wheels).
- Les filtres de l'API sont passés en **paramètres SQL** (pas d'injection possible). Les erreurs 503 renvoient un message générique, sans détail interne.
- Prometheus n'est pas exposé publiquement. Grafana est protégé par un mot de passe aléatoire. Sur le VPS, le port de l'API Kubernetes est réservé à l'IP de l'administrateur.

## Code réutilisé

| Origine | Fichiers | Utilisation |
|---|---|---|
| Starter kit EFREI (Santoudllo) | `starter/api/dott_api.py`, `starter/api/weather_api.py`, `starter/main.py`, `tests/test_dott_api.py`, `tests/test_weather_api.py`, `data/sample.json` | J'utilise les clients API comme couche d'extraction, enveloppés par `data_pipeline/extract.py`, qui ajoute les tentatives multiples. Seule modification : le formatage des imports par le linter |
| Charts Helm publics | `prometheus-community/kube-prometheus-stack` | Supervision, configurée par mes values |
| Images officielles | `postgres:16-alpine`, `cassandra:4.1`, `python:3.12-slim`, `node:24-alpine`, `nginxinc/nginx-unprivileged`, `rancher/k3s` | Bases des images et services |

Tout le reste est développé pour ce projet : l'ETL, l'API, le dashboard, les tests, la CI/CD, les manifests et la supervision.
