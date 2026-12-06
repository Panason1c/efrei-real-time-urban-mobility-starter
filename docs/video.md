# Vidéo de présentation : déroulé (10 min)

Objectif : montrer une démonstration **réelle**, sur le cluster du VPS, qui couvre les 7 points du §7.2. Le minutage est indicatif.

## Avant d'enregistrer

- Ouvrir les onglets :
  - dashboard (`http://<IP>/`) ;
  - Swagger (`/docs`) ;
  - Grafana (`/grafana`, déjà connecté) ;
  - GitHub Actions ;
  - SonarQube Cloud ;
  - Docker Hub.
- Ouvrir un terminal avec `KUBECONFIG` pointant sur le VPS.
- Préparer un petit commit visible, par exemple modifier un libellé du dashboard, sans le pousser.
- Vérifier que `kubectl -n mobility get pods` affiche tous les pods en `Running`.

## Déroulé

| Minute | Séquence | À montrer | À dire |
|---|---|---|---|
| 0:00–1:00 | **Projet et architecture** | README : schéma Mermaid | Sources (Dott, Open-Meteo), ETL toutes les 5 min, PostgreSQL pour l'état courant contre Cassandra pour l'historique RF=3, API, React, CI/CD, K3s, supervision |
| 1:00–3:00 | **Dashboard métier** | Les 8 KPI, la carte (clic sur un vélo → fiche), les graphiques. Puis le bouton **« Batterie < 20 % »** : la carte, les KPI et le tableau se mettent à jour. Ajouter un filtre d'autonomie, puis Actualiser | Données réelles (environ 5 300 vélos), date de la dernière ingestion, seuils rouge/orange/vert, la règle « disponible » est une estimation |
| 3:00–4:30 | **Tests et qualité** | `pytest` (93 tests) et `npm run test:coverage` ; SonarQube : couverture d'environ 96 %, 0 % de duplication, **Quality Gate validé** ; journal d'un run bloqué par le Quality Gate | Le seuil de 80 % est bloquant à deux niveaux. Exclusions justifiées. Le Quality Gate a bien arrêté un build (vulnérabilités des Dockerfiles), corrigé ensuite |
| 4:30–6:30 | **CI/CD en direct** | `git push` du petit commit, puis GitHub Actions : tests, sonar, build-push (matrice), verify-images, deploy. Docker Hub : nouveau tag `sha-xxxxxxx` | GitHub Actions à la place de Jenkins (tableau de correspondance). Tags immuables liés au commit. Secrets dans GitHub |
| 6:30–7:45 | **Kubernetes sur le VPS** | `kubectl -n mobility get pods,svc,pvc,ingress -o wide` ; `rollout history` ; le libellé modifié est visible sur le dashboard ; démonstration de `kubectl rollout undo deployment/mobility-dashboard` | Deployments contre StatefulSets, ConfigMap et Secret, probes, RollingUpdate sans coupure, rollback |
| 7:45–9:15 | **Cassandra RF=3** | `nodetool status` (3 UN) ; `DESCRIBE KEYSPACE` (RF 3) ; en direct, `kubectl scale sts/cassandra --replicas=2`, puis `CONSISTENCY ALL` (échec) et `CONSISTENCY QUORUM` (succès) ; retour à 3. Tableau du scénario 5 dans `docs/cassandra.md` | Différence entre RF et CL ; ONE/QUORUM/ALL et le nombre de pannes tolérées ; lecture périmée en ONE ; R + W > RF ; repair |
| 9:15–10:00 | **Supervision** | Grafana : le panneau « Nœuds Cassandra prêts » est descendu à 2 pendant la démonstration ; mémoire par pod ; latence et erreurs de l'API ; âge de l'ingestion ; Prometheus → Alerts | Supervision technique contre dashboard métier ; alertes ; conclusion |

## Commandes utiles pendant l'enregistrement

```bash
kubectl -n mobility get pods,svc,pvc,ingress -o wide
kubectl -n mobility rollout history deployment/mobility-dashboard
kubectl -n mobility rollout undo deployment/mobility-dashboard
kubectl -n mobility exec cassandra-0 -- nodetool status
kubectl -n mobility exec cassandra-0 -- cqlsh -e "DESCRIBE KEYSPACE mobility" | head -2
kubectl -n mobility scale statefulset/cassandra --replicas=2
kubectl -n mobility exec cassandra-0 -- cqlsh -e "CONSISTENCY ALL; SELECT * FROM mobility.consistency_tests LIMIT 1;"
kubectl -n mobility exec cassandra-0 -- cqlsh -e "CONSISTENCY QUORUM; SELECT * FROM mobility.consistency_tests LIMIT 1;"
kubectl -n mobility scale statefulset/cassandra --replicas=3
```
