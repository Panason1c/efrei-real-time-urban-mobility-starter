# Stockage des données

Les schémas sont versionnés avec le pipeline, qui les applique au démarrage (scripts idempotents) :

- PostgreSQL : [data_pipeline/sql/postgres_schema.sql](../data_pipeline/sql/postgres_schema.sql) — état courant, référentiel, météo, KPI, journal des collectes ;
- Cassandra : [data_pipeline/sql/cassandra_schema.cql](../data_pipeline/sql/cassandra_schema.cql) — historique des snapshots (clés de partition par véhicule et par heure, TTL 30 jours).

Rôle de chaque base et stratégie d'alimentation : [data_pipeline/README.md](../data_pipeline/README.md#rôle-des-deux-stockages).
Réplication Cassandra (RF=3) et tests de cohérence : [docs/cassandra.md](../docs/cassandra.md).
