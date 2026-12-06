# Backend – API FastAPI

Elle lit les données de PostgreSQL (état courant, KPI, météo) et de Cassandra (historique d'un véhicule). La documentation Swagger est servie sur `/docs`, ReDoc sur `/redoc`.

## Lancer

```bash
docker compose up -d --build api                         # http://localhost:8000/docs
# ou en local :
uvicorn backend.app.main:app --reload
```

## Endpoints

| Méthode | Route | Description |
|---|---|---|
| GET | `/api/health` | Santé de l'API. PostgreSQL injoignable → 503 `down`. Cassandra injoignable → 200 `degraded` |
| GET | `/api/vehicles` | Véhicules du dernier snapshot, filtrés et paginés (`limit` ≤ 10 000, `offset`) |
| GET | `/api/vehicles/{bike_id}` | Fiche d'un véhicule (404 s'il est inconnu) |
| GET | `/api/vehicles/{bike_id}/history` | Historique tiré de Cassandra (503 si Cassandra est indisponible) |
| GET | `/api/vehicle-types` | Référentiel des types de véhicules |
| GET | `/api/kpis` | Total, disponibles (nombre et %), désactivés, réservés, critiques, faibles, batterie moyenne, autonomie moyenne |
| GET | `/api/stats/battery-distribution` | Répartition de la batterie en 10 tranches de 10 % |
| GET | `/api/stats/range-distribution` | Répartition de l'autonomie en 10 tranches de 10 km |
| GET | `/api/stats/status` · `/vehicle-types` · `/battery-levels` | Nombre de véhicules par statut, par type et par niveau de batterie |
| GET | `/api/history/kpis?from=&to=` | Évolution des KPI, une ligne par collecte. Par défaut : les dernières 24 h |
| GET | `/api/meta/last-ingestion` | Date et statut de la dernière collecte, âge en secondes |
| GET | `/api/weather/current` | Dernière observation météo |
| GET | `/metrics` | Métriques Prometheus : métriques HTTP, plus `mobility_last_ingestion_age_seconds`, `mobility_vehicles_total`, `mobility_vehicles_critical`, `mobility_postgres_up`, `mobility_cassandra_up` |

**Filtres communs** (sur `/vehicles`, `/kpis` et `/stats/*`) : `battery_min`, `battery_max` (borne exclue), `range_min`, `range_max`, `available`, `status`, `battery_level`, `vehicle_type`.

Exemple pour le cas d'usage du cahier des charges, les véhicules dont la batterie est inférieure à 20 % : `GET /api/vehicles?battery_max=20`.

## Gestion des erreurs

- **422** : paramètre invalide, ou bornes incohérentes (`battery_min` > `battery_max`, `from` > `to`).
- **404** : ressource introuvable.
- **503** : base indisponible. Le message reste générique : aucun détail interne n'est exposé.

## Variables d'environnement

Les variables `POSTGRES_*` et `CASSANDRA_*` sont les mêmes que pour l'ETL (voir `.env.example`). S'y ajoutent :

- `CASSANDRA_READ_CONSISTENCY` : niveau de cohérence des lectures, `LOCAL_QUORUM` par défaut ;
- `CORS_ORIGINS` : origines autorisées, séparées par des virgules ;
- `APP_VERSION` : version de l'application, fixée au build de l'image.
