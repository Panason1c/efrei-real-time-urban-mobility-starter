# Livrables et preuves

Ce document reprend les livrables du §7 du cahier des charges. Pour chacun, il indique où il se trouve et renvoie aux captures de [docs/preuves/](preuves/).

- Branche de travail : **`Arnaud`**. La CI, les images et SonarQube Cloud utilisent tous cette branche.
- Statut : Fait (vérifié) · À finaliser · À faire

| # | Livrable | Statut |
|---|---|---|
| 1 | Dépôt GitHub | Fait |
| 2 | Pipeline CI/CD (GitHub Actions à la place de Jenkins) | Fait (le job de déploiement attend le VPS) |
| 3 | Tests et SonarQube | Fait |
| 4 | Images Docker | Fait |
| 5 | Déploiement Kubernetes | Fait en local |
| 6 | Cassandra | Fait en local, à rejouer sur le VPS |
| 7 | Dashboard métier | Fait |
| 8 | Monitoring | Fait |
| 9 | Documentation | Fait |

---

## 1. Dépôt GitHub

- Dépôt : https://github.com/Panason1c/efrei-real-time-urban-mobility-starter
- Branche : [`Arnaud`](https://github.com/Panason1c/efrei-real-time-urban-mobility-starter/tree/Arnaud)
- Organisation du code : `data_pipeline/` (ETL), `backend/` (API), `frontend/` (dashboard), `k8s/`, `monitoring/`, `cassandra-tests/`, `docs/`

---

## 2. Pipeline CI/CD

Le workflow est dans [.github/workflows/ci-cd.yml](../.github/workflows/ci-cd.yml) et documenté dans [ci-cd.md](ci-cd.md). Il enchaîne les étapes suivantes :

1. Tests Python et tests du dashboard React
2. Analyse SonarQube avec Quality Gate bloquant
3. Construction et publication des 3 images (matrice)
4. Vérification des images publiées
5. Déploiement Kubernetes

![Exécution du pipeline](preuves/02-pipeline-run.png)

*Le run n°12 sur `Arnaud` (commit `f3d4bf1`) est vert en 3 min 22 s. Le job « Déploiement Kubernetes » est volontairement ignoré tant que `DEPLOY_ENABLED` n'est pas activé, c'est-à-dire tant que le VPS n'est pas prêt.*

---

## 3. Tests et SonarQube

- Tests Python : `tests/` (93 tests, couverture d'environ 95 %, seuil `--cov-fail-under=80`)
- Tests du dashboard : `frontend/src/**/*.test.*` (37 tests, seuils Vitest à 80 %)
- SonarQube Cloud : projet `Panason1c_efrei-real-time-urban-mobility-starter`, Quality Gate « Sonar way », avec attente du résultat (`sonar.qualitygate.wait=true`) qui bloque le pipeline en cas d'échec

![Quality Gate SonarQube](preuves/03-sonar-quality-gate.png)

*Quality Gate **Passed** sur `Arnaud` : 0 problème de sécurité, de fiabilité ou de maintenabilité, **96 % de couverture** et 0 % de duplication.*

---

## 4. Images Docker

Les Dockerfiles se trouvent dans [data_pipeline/Dockerfile](../data_pipeline/Dockerfile), [backend/Dockerfile](../backend/Dockerfile) et [frontend/Dockerfile](../frontend/Dockerfile). Les images sont construites sans utilisateur root, à partir de dépendances verrouillées par hash.

Elles sont publiées sur Docker Hub :

- https://hub.docker.com/r/panason1c/mobility-api
- https://hub.docker.com/r/panason1c/mobility-etl
- https://hub.docker.com/r/panason1c/mobility-dashboard

Chaque image reçoit un tag `sha-<commit>`, qui assure la traçabilité, et un tag au nom de la branche.

![Tags mobility-api](preuves/04-dockerhub-api.png)
![Tags mobility-etl](preuves/04-dockerhub-etl.png)
![Tags mobility-dashboard](preuves/04-dockerhub-dashboard.png)

*Les trois images portent le tag `sha-f3d4bf1`, c'est-à-dire le commit du run n°12.*

![Pull et exécution de l'image](preuves/04-docker-pull-run.png)

*L'image `mobility-dashboard:Arnaud`, téléchargée depuis Docker Hub, démarre sans le code source.*

---

## 5. Déploiement Kubernetes

Les manifests sont dans [k8s/](../k8s/) et documentés dans [deploiement.md](deploiement.md). On y trouve :

- un namespace, une ConfigMap et un Secret généré par script ;
- deux StatefulSets, PostgreSQL et Cassandra ×3, avec leurs PVC ;
- des Deployments pour l'API et le dashboard, en RollingUpdate avec `maxUnavailable: 0` ;
- un CronJob ETL qui tourne toutes les 5 minutes ;
- un Ingress Traefik.

![Pods, services, PVC et ingress](preuves/05-k8s-pods.png)

*Tous les workloads sont `Running` et les 4 PVC sont `Bound`. Les ETL récents sont `Completed`. Les deux pods ETL en `Error` datent d'un redémarrage du cluster et ne se sont pas reproduits. L'historique de rollout de `mobility-api` montre la révision 4 (« test CI »), sur laquelle le rollback a été testé.*

**VPS (à faire)** : les étapes sont décrites dans [deploiement.md](deploiement.md) (`deploy.sh`, `install.sh`, secret `KUBECONFIG_B64`, `DEPLOY_ENABLED=true`). L'URL publique sera ajoutée ensuite.

---

## 6. Cassandra

- Cluster de 3 nœuds en StatefulSet avec un PVC par nœud : [k8s/cassandra.yaml](../k8s/cassandra.yaml)
- Keyspace en `NetworkTopologyStrategy`, `{'datacenter1': 3}`, soit **RF = 3**
- Analyse détaillée : [cassandra.md](cassandra.md)
- Script de test : [cassandra-tests/run_scenarios.sh](../cassandra-tests/run_scenarios.sh)

![nodetool status](preuves/06-cassandra-status.png)

*Les 3 nœuds sont `UN` (Up/Normal) et chacun possède 100 % des données, ce qui correspond à RF = 3.*

### Résultats des tests de cohérence

Journal complet : [run-20261206T132857Z.log](../cassandra-tests/results/run-20261206T132857Z.log)

| Scénario | Nœuds UP | ONE | QUORUM | ALL |
|---|---|---|---|---|
| 1. Cluster sain | 3/3 | OK | OK | OK |
| 2. Un nœud arrêté | 2/3 | OK | OK | Échec `required_replicas: 3, alive_replicas: 2` |
| 3. Retour du nœud | 3/3 | Le nœud isolé relit les écritures faites pendant son absence (hinted handoff) ; après `repair`, lecture ALL OK | | |
| 4. Deux nœuds arrêtés | 1/3 | OK | Échec `required_replicas: 2, alive_replicas: 1` | Échec |
| 5. Réplica en retard | 3/3 | Le nœud isolé lit `v1`, une valeur périmée | La lecture renvoie `v2`, la plus récente. Après une écriture puis une lecture en QUORUM (W + R = 4 > RF = 3), elle renvoie `v3` | `repair` : le nœud isolé lit `v3` |

Extrait du scénario 2 (un nœud arrêté) :

```text
$ kubectl scale statefulset/cassandra --replicas=2
DN  10.42.0.140  ...  7af5b2ba-...  rack1

CONSISTENCY ONE;    INSERT ... 'r132857-s2-ONE'     => RÉSULTAT : SUCCÈS
CONSISTENCY QUORUM; INSERT ... 'r132857-s2-QUORUM'  => RÉSULTAT : SUCCÈS
CONSISTENCY ALL;    INSERT ... 'r132857-s2-ALL'
  Unavailable: Cannot achieve consistency level ALL
  info={'consistency': 'ALL', 'required_replicas': 3, 'alive_replicas': 2}
=> RÉSULTAT : ÉCHEC (code 2)
```

Extrait du scénario 5 (lecture périmée en ONE, puis corrigée par QUORUM) :

```text
[cassandra-2 isolé] CONSISTENCY ONE;    SELECT ... 'r132857-s5'  ->  v1   (périmée)
[cassandra-2]       CONSISTENCY QUORUM; SELECT ... 'r132857-s5'  ->  v2   (plus récente gagne)
[cassandra-0]       CONSISTENCY QUORUM; UPDATE ... SET value = 'v3'
[cassandra-2]       CONSISTENCY QUORUM; SELECT ... 'r132857-s5'  ->  v3
nodetool repair -full  ->  Repair completed successfully
[cassandra-2 isolé] CONSISTENCY ONE;    SELECT ... 'r132857-s5'  ->  v3   (convergé)
```

---

## 7. Dashboard métier

Le code est dans [frontend/](../frontend/) (React, Vite, Recharts, Leaflet). Les données arrivent par l'API FastAPI, qui interroge PostgreSQL pour l'état courant et Cassandra pour l'historique.

![Vue générale](preuves/07-dashboard-vue.webp)

*La vue générale affiche 4 989 véhicules Dott à Paris, les KPI, la carte colorée selon le niveau de batterie, la liste des véhicules à batterie faible et les répartitions. L'heure de la dernière ingestion et la météo sont indiquées en haut.*

![Filtre batterie < 20 %](preuves/07-dashboard-critiques.webp)

*Avec le filtre « Batterie < 20 % », il reste 491 véhicules critiques à recharger en priorité.*

![Fiche véhicule](preuves/07-dashboard-fiche.png)

*Un clic sur un véhicule de la carte ouvre sa fiche : identifiant, type, batterie, autonomie, statut, position et dernière remontée.*

---

## 8. Monitoring

La configuration est dans [monitoring/](../monitoring/) et documentée dans [monitoring.md](monitoring.md) :

- kube-prometheus-stack ;
- un ServiceMonitor pour l'API (`/metrics`) ;
- une PrometheusRule avec 8 alertes ;
- un dashboard Grafana provisionné par ConfigMap.

![Grafana : disponibilité des services](preuves/08-grafana-disponibilite.png)

*La section « Disponibilité des services » montre 2 pods API scrapés, PostgreSQL et Cassandra UP vus par l'API, 3 nœuds Cassandra sur 3 prêts, 0 pod non prêt et l'âge de la dernière collecte. Les données s'interrompent entre 15 h 10 et 16 h 30 : c'est l'arrêt du cluster local, que l'on retrouve aussi sur les autres panneaux.*

![Grafana : ressources](preuves/08-grafana-ressources.png)

*La section « Ressources » montre le CPU et la mémoire par pod, la mémoire rapportée à la limite, les redémarrages, la charge du nœud et l'occupation des volumes persistants.*

---

## 9. Documentation

| Sujet | Document |
|---|---|
| Architecture, installation, variables d'environnement | [README.md](../README.md) |
| Pipeline CI/CD | [ci-cd.md](ci-cd.md) |
| Déploiement, mise à jour, rollback | [deploiement.md](deploiement.md) |
| Cassandra : réplication et cohérence | [cassandra.md](cassandra.md) |
| Supervision | [monitoring.md](monitoring.md) |

---
