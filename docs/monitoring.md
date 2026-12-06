# Supervision technique : Prometheus et Grafana

## Dashboard métier et supervision technique : deux outils distincts

| | Dashboard métier (React) | Supervision technique (Grafana) |
|---|---|---|
| Public | Opérateurs de la flotte | Équipe d'exploitation (DevOps) |
| Question posée | « Où sont les vélos à recharger ? » | « La plateforme fonctionne-t-elle ? » |
| Données | Véhicules, batterie, autonomie, météo (PostgreSQL, Cassandra, via l'API) | Métriques techniques : disponibilité, ressources, latence, erreurs (Prometheus) |
| Exemples | Nombre de véhicules critiques, carte | Pod non prêt, nœud Cassandra down, mémoire proche de la limite, âge de la dernière collecte |

## Architecture

Le chart **kube-prometheus-stack**, en version 94.4.2, est installé par le contrôleur Helm intégré à K3s (ressource `HelmChart`, dans [monitoring/kube-prometheus-stack.yaml](../monitoring/kube-prometheus-stack.yaml)). Il apporte :

- **Prometheus**, avec 7 jours de rétention et un volume persistant de 5 Gi ;
- **kube-state-metrics**, qui fournit l'état des objets Kubernetes : pods prêts, réplicas, jobs, redémarrages, limites ;
- **node-exporter**, pour le CPU, la mémoire et le disque du nœud ;
- les métriques des conteneurs (**cAdvisor**) et des volumes, collectées sur le kubelet ;
- **Grafana**, avec Prometheus déjà configuré comme source de données.

S'y ajoute un **ServiceMonitor** `mobility-api`, qui collecte `/metrics` sur chaque pod de l'API toutes les 30 s. Ces métriques sont :
- **métriques HTTP** : `http_requests_total` (par route et par code), `http_request_duration_seconds` (histogramme de latence) ;
- **métriques métier et techniques** :
  - `mobility_last_ingestion_age_seconds` : âge de la dernière collecte réussie ;
  - `mobility_postgres_up` et `mobility_cassandra_up` : joignabilité des bases depuis l'API ;
  - `mobility_vehicles_total` et `mobility_vehicles_critical`.

**Cassandra** est surveillé de deux façons :
- **Côté Kubernetes** : la sonde de disponibilité d'un pod Cassandra n'est vraie que si ce nœud est `UN` dans `nodetool status`. `kube_pod_status_ready{pod=~"cassandra-.*"}` indique donc, nœud par nœud, si l'instance fait partie de l'anneau.
- **Côté client** : `mobility_cassandra_up` indique si l'API arrive à interroger le cluster.

> On pourrait ajouter un exporteur JMX en sidecar pour suivre les métriques internes de Cassandra (latences de lecture et d'écriture, compactions, hints). Je ne l'ai pas fait, pour limiter la mémoire utilisée sur un VPS unique.

## Dashboard « Urban Mobility — Supervision technique »

Fichier : [monitoring/dashboards/mobility-supervision.json](../monitoring/dashboards/mobility-supervision.json). Il est chargé automatiquement grâce à une ConfigMap portant le label `grafana_dashboard=1`. Il contient 23 panneaux répartis en trois sections.

| Section | Panneaux | Ce qu'on y détecte |
|---|---|---|
| Disponibilité | API UP, PostgreSQL et Cassandra vus par l'API, **nœuds Cassandra prêts sur 3**, **pods non prêts**, âge de la dernière collecte, tableau de l'état de chaque pod, réplicas disponibles par rapport aux réplicas désirés | **Un pod indisponible**, **une instance Cassandra injoignable** (moins de 3, rouge en dessous de 2 car le QUORUM devient impossible) |
| Ressources | CPU et mémoire par pod, **mémoire rapportée à la limite**, redémarrages, CPU et mémoire du nœud, remplissage des volumes | **Une dégradation des ressources** : risque d'arrêt pour manque de mémoire, boucle de redémarrages, disque plein |
| API et pipeline | Requêtes par seconde par route, taux de 5xx, latence p50 et p95, jobs ETL réussis ou en échec, âge de la collecte, taille de la flotte | Lenteur ou erreurs de l'API, pipeline de collecte bloqué |

## Alertes (PrometheusRule `mobility-alerts`)

| Alerte | Condition |
|---|---|
| `MobilityApiDown` | Aucun pod de l'API n'est collecté depuis 2 min |
| `CassandraNodeNotReady` | Moins de 3 nœuds Cassandra prêts depuis 2 min |
| `CassandraUnreachableFromApi` / `PostgresUnreachableFromApi` | Une base est injoignable depuis l'API |
| `IngestionStale` | Aucune collecte réussie depuis plus de 15 min |
| `PodRestarting` | Plus de 2 redémarrages en 15 min |
| `ContainerMemoryNearLimit` | Plus de 90 % de la limite mémoire pendant 5 min |
| `ApiHighErrorRate` | Plus de 5 % de réponses 5xx pendant 5 min |

Les alertes se consultent dans **Prometheus → Alerts**. Alertmanager, qui sert à envoyer les notifications par mail ou Slack, est désactivé pour économiser des ressources ; on peut le réactiver dans les values du chart.

## Accès

```bash
# Installation (après le déploiement de l'application)
./monitoring/scripts/install.sh

# Grafana : http://<IP>/grafana/  (utilisateur « admin »)
kubectl -n monitoring get secret grafana-admin -o jsonpath='{.data.admin-password}' | base64 -d; echo

# Prometheus : volontairement non exposé sur Internet
kubectl -n monitoring port-forward svc/kps-prometheus 9090:9090   # http://localhost:9090
```

Le mot de passe Grafana est généré aléatoirement dans un Secret Kubernetes et n'apparaît jamais dans Git.

## Vérification effectuée (cluster K3s local)

- Cibles Prometheus `up` : `mobility-api` (2 pods), kube-state-metrics, kubelet/cAdvisor (3), node-exporter, apiserver, coredns, opérateur.
- Requêtes vérifiées : `up{job="mobility-api"}` = 1 ×2, `mobility_cassandra_up` = 1, `mobility_last_ingestion_age_seconds` ≈ quelques secondes,
  nœuds Cassandra prêts = 3, mémoire par pod (~0,9 Go par nœud Cassandra), mémoire du nœud.
- Grafana : `/grafana/login` répond, datasource `Prometheus` (uid `prometheus`) et dashboard « Urban Mobility — Supervision technique » provisionnés.
- **Détection de panne** : `kubectl -n mobility scale statefulset/cassandra --replicas=2` → le panneau « Nœuds Cassandra prêts / 3 »
  passe à **2** et l'alerte **`CassandraNodeNotReady`** apparaît (`pending`, puis `firing` après 2 min). Retour à 3 nœuds → résolution.

> Sur le poste de développement, K3s tourne dans Docker avec 8 Go : la charge disque cumulée (3 Cassandra + Prometheus + base
> SQLite de K3s) a provoqué deux redémarrages du plan de contrôle pendant l'installation (`Slow SQL` puis arrêt de K3s).
> Les workloads sont repartis seuls (probes, StatefulSets, volumes persistants). Le VPS cible (16 Go, disque dédié) évite cette contention.
