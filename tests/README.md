# Tests

| Fichier | Périmètre |
|---|---|
| `test_rules.py` | Règles métier : seuils batterie 20 % / 40 %, disponibilité, statut, normalisation batterie |
| `test_transform.py` | Nettoyage Pandas : identifiants, doublons, coordonnées, valeurs invalides, météo UTC, KPI |
| `test_extract.py` | Retries / backoff, flux GBFS valides et invalides |
| `test_loaders.py` | Chargements PostgreSQL et Cassandra (drivers simulés), rendu du schéma CQL |
| `test_pipeline.py` | Orchestration : statuts success / partial / failed, configuration |
| `test_api.py` | Tous les endpoints FastAPI, filtres, erreurs 422/404/503, `/metrics` |
| `test_repository.py` | Requêtes SQL/CQL, distributions, reconnexion Cassandra |
| `test_dott_api.py`, `test_weather_api.py` | Clients du starter kit |

Tests du dashboard : `frontend/src/**/*.test.{js,jsx}` (Vitest + Testing Library).
Exécution, couverture et Quality Gate : voir le [README principal](../README.md#tests-couverture-et-quality-gate).
