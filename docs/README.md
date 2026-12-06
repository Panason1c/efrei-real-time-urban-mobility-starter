# Documentation

| Document | Contenu |
|---|---|
| [../README.md](../README.md) | Vue d'ensemble : architecture, choix, installation, variables d'environnement, tests, pipeline, déploiement, Cassandra, supervision, sécurité |
| [ci-cd.md](ci-cd.md) | Pipeline GitHub Actions : correspondance avec Jenkins, tags des images, secrets, configuration de Docker Hub et SonarQube, périmètre de couverture |
| [deploiement.md](deploiement.md) | Kubernetes : préparation du VPS, premier déploiement, déploiement continu, mise à jour, **rollback**, vérifications |
| [cassandra.md](cassandra.md) | RF=3, différence entre RF et niveau de cohérence, protocole et résultats des 5 scénarios ONE/QUORUM/ALL |
| [monitoring.md](monitoring.md) | Prometheus et Grafana : métriques, dashboard, alertes, accès, dashboard métier par rapport à la supervision |
| [livrables.md](livrables.md) | Correspondance entre chaque exigence du cahier des charges et sa preuve dans le dépôt |
| [video.md](video.md) | Déroulé de la vidéo de présentation (10 min) |
| [architecture.png](architecture.png) | Vue conceptuelle fournie par le starter kit |

Documentation technique par composant : [data_pipeline](../data_pipeline/README.md) (transformations, règles métier, rôle des stockages), [backend](../backend/README.md) (endpoints), [frontend](../frontend/README.md), [k8s](../k8s/README.md), [monitoring](../monitoring/README.md).
