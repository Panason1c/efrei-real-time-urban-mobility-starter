-- Cassandra : historique des snapshots (séries temporelles).
-- {keyspace}, {replication} et {ttl} sont remplacés par l'ETL à partir de la configuration.
-- En production (K8s, 3 nœuds) : {'class': 'NetworkTopologyStrategy', 'datacenter1': 3}.

CREATE KEYSPACE IF NOT EXISTS {keyspace}
  WITH replication = {replication};

-- Historique d'un véhicule : une partition par véhicule, snapshots du plus récent au plus ancien.
CREATE TABLE IF NOT EXISTS {keyspace}.vehicle_snapshots_by_vehicle (
    bike_id         text,
    snapshot_ts     timestamp,
    vehicle_type_id text,
    lat             double,
    lon             double,
    battery_pct     double,
    range_km        double,
    is_disabled     boolean,
    is_reserved     boolean,
    status          text,
    battery_level   text,
    last_reported   timestamp,
    PRIMARY KEY ((bike_id), snapshot_ts)
) WITH CLUSTERING ORDER BY (snapshot_ts DESC)
  AND default_time_to_live = {ttl};

-- Requêtes temporelles : une partition par heure (taille bornée), toute la flotte à un instant.
CREATE TABLE IF NOT EXISTS {keyspace}.vehicle_snapshots_by_hour (
    snapshot_hour   timestamp,
    snapshot_ts     timestamp,
    bike_id         text,
    vehicle_type_id text,
    lat             double,
    lon             double,
    battery_pct     double,
    range_km        double,
    is_disabled     boolean,
    is_reserved     boolean,
    status          text,
    battery_level   text,
    last_reported   timestamp,
    PRIMARY KEY ((snapshot_hour), snapshot_ts, bike_id)
) WITH CLUSTERING ORDER BY (snapshot_ts DESC, bike_id ASC)
  AND default_time_to_live = {ttl};

-- Table dédiée aux tests de cohérence ONE / QUORUM / ALL.
CREATE TABLE IF NOT EXISTS {keyspace}.consistency_tests (
    id         text PRIMARY KEY,
    value      text,
    written_at timestamp
);
