# Data Pipeline (ETL)

Collecte Dott GBFS + Open-Meteo, nettoyage Pandas, chargement PostgreSQL (état courant) et Cassandra (historique).

## Lancer

```bash
cp .env.example .env          # renseigner POSTGRES_PASSWORD
docker compose up -d --build  # postgres + cassandra + etl (boucle toutes les 5 min)
docker compose logs -f etl
```

Hors Docker : `python -m data_pipeline` (boucle) ou `python -m data_pipeline --once` (une collecte, utilisé par le CronJob Kubernetes).

## Modules

| Module | Rôle |
|---|---|
| `extract.py` | Réutilise les clients `starter/api` (code du starter kit EFREI) + 3 tentatives avec backoff exponentiel |
| `transform.py` | Nettoyage, validation, normalisation, calcul des KPI |
| `rules.py` | Règles métier : seuils batterie, disponibilité, statut |
| `load_postgres.py` | Upsert de l'état courant (transaction unique), météo, KPI, journal `ingestion_runs` |
| `load_cassandra.py` | Historisation des snapshots (2 tables, écritures concurrentes, consistency configurable) |
| `pipeline.py` | Orchestration et gestion des erreurs |
| `sql/` | Schémas PostgreSQL et Cassandra (idempotents, appliqués au démarrage) |

## Source observée (6 déc. 2026)

`free_bike_status` : ~5 300 véhicules, tous `dott_bicycle` (vélo à assistance électrique, autonomie max 100 km), `ttl` = 300 s → collecte toutes les 5 min. `current_fuel_percent` est une fraction 0–1.

## Transformations

| Contrôle | Règle |
|---|---|
| `bike_id` absent ou vide | ligne supprimée |
| Doublons `bike_id` | on garde la remontée `last_reported` la plus récente |
| Coordonnées | numériques et dans l'emprise Paris + petite couronne (lat 48.70–49.05, lon 2.05–2.65), sinon ligne supprimée |
| Batterie | `current_fuel_percent` ∈ [0,1] → ×100 ; ∈ ]1,100] → déjà en % ; sinon NULL (niveau `unknown`) |
| Autonomie | `current_range_meters / 1000` (km) ; négatif ou absent → NULL |
| `is_disabled` / `is_reserved` | absents ou invalides → `false` |
| `last_reported` | timestamp Unix → UTC ; absent, ≤ 0 ou > 1 h dans le futur → NULL |
| Météo | heure locale Open-Meteo convertie en UTC ; valeurs hors bornes physiques → NULL |

Chaque collecte enregistre ces compteurs dans `ingestion_runs.quality_report` (JSON).

## Règles métier

- Niveau batterie : **critique** < 20 % (rouge), **faible** 20–40 % (orange), **correct** ≥ 40 % (vert).
- **Disponible** = `not is_disabled and not is_reserved`. C'est une estimation à partir des indicateurs GBFS, **pas une garantie de disponibilité commerciale**.
- Statut : `disabled` est prioritaire sur `reserved`, sinon `available`.

## Rôle des deux stockages

- **PostgreSQL** : ce que lit le dashboard. `vehicles_current` contient uniquement le dernier snapshot (les véhicules qui ont disparu du flux sont supprimés). On y trouve aussi `vehicle_types`, `weather_observations`, `kpi_history` (une ligne par collecte, pour les courbes d'évolution) et `ingestion_runs`.
- **Cassandra** : l'historique complet, conservé 30 jours (TTL).
  - `vehicle_snapshots_by_vehicle` : clé de partition `bike_id`, clustering `snapshot_ts DESC`. Sert à afficher l'historique d'un véhicule.
  - `vehicle_snapshots_by_hour` : clé de partition `snapshot_hour`. Sert à retrouver toute la flotte à une heure donnée ; partitionner par heure limite la taille de chaque partition (~64 000 lignes).
- **Alimentation** : aucune réplication entre les deux bases. Le pipeline écrit d'abord dans PostgreSQL, ce qui est bloquant. Il écrit ensuite dans Cassandra : un échec à cette étape donne le statut `partial` sans bloquer l'état courant. Une météo indisponible donne aussi `partial`, et la collecte continue sans météo.
