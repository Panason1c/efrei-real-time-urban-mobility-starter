"""Accès aux données : PostgreSQL (état courant, KPI) et Cassandra (historique véhicule)."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from backend.app.filters import VehicleFilters

VEHICLE_COLUMNS = (
    "bike_id, vehicle_type_id, lat, lon, battery_pct, range_km, is_disabled, is_reserved, "
    "is_available, status, battery_level, last_reported, snapshot_ts"
)
BUCKET_COUNT = 10


class CassandraUnavailable(RuntimeError):
    """Historique indisponible (Cassandra non configuré ou injoignable)."""


def fill_buckets(rows: list[dict[str, Any]], width: float, unit: str) -> list[dict[str, Any]]:
    """Complète les tranches vides : 10 tranches de `width`, la dernière inclut le maximum."""
    counts = {int(r["bucket"]): int(r["count"]) for r in rows}
    buckets = []
    for i in range(BUCKET_COUNT):
        low, high = i * width, (i + 1) * width
        label = f"{low:g}-{high:g} {unit}" if i < BUCKET_COUNT - 1 else f"≥ {low:g} {unit}"
        buckets.append({"label": label, "min": low, "max": high, "count": counts.get(i, 0)})
    return buckets


class Repository:
    def __init__(self, pool: Any, cassandra: Any | None = None, keyspace: str = "mobility"):
        self._pool = pool
        self._cassandra = cassandra
        self._keyspace = keyspace

    # --- utilitaires -------------------------------------------------------
    def _query(self, sql: str, args: list[Any] | tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        from psycopg.rows import dict_row

        with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, args)
            return list(cur.fetchall())

    def _one(self, sql: str, args: list[Any] | tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = self._query(sql, args)
        return rows[0] if rows else None

    # --- santé -------------------------------------------------------------
    def ping_postgres(self) -> bool:
        try:
            self._query("SELECT 1 AS ok")
            return True
        except Exception:  # noqa: BLE001 - toute erreur = base indisponible
            return False

    def ping_cassandra(self) -> str:
        if self._cassandra is None:
            return "disabled"
        try:
            self._cassandra.execute("SELECT release_version FROM system.local")
            return "ok"
        except Exception:  # noqa: BLE001
            return "down"

    # --- véhicules ---------------------------------------------------------
    def list_vehicles(self, filters: VehicleFilters, limit: int, offset: int) -> tuple[int, list[dict]]:
        where, args = filters.where()
        total = self._one(f"SELECT count(*) AS n FROM vehicles_current {where}", args)
        items = self._query(
            f"SELECT {VEHICLE_COLUMNS} FROM vehicles_current {where} "
            "ORDER BY battery_pct ASC NULLS LAST, bike_id LIMIT %s OFFSET %s",
            [*args, limit, offset],
        )
        return int(total["n"]) if total else 0, items

    def get_vehicle(self, bike_id: str) -> dict[str, Any] | None:
        return self._one(f"SELECT {VEHICLE_COLUMNS} FROM vehicles_current WHERE bike_id = %s", [bike_id])

    def vehicle_history(self, bike_id: str, limit: int) -> list[dict[str, Any]]:
        if self._cassandra is None:
            raise CassandraUnavailable("Cassandra non configuré")
        try:
            rows = self._cassandra.execute(
                f"SELECT snapshot_ts, lat, lon, battery_pct, range_km, status, battery_level "
                f"FROM {self._keyspace}.vehicle_snapshots_by_vehicle WHERE bike_id = %s LIMIT %s",
                (bike_id, limit),
            )
        except Exception as exc:  # noqa: BLE001
            raise CassandraUnavailable(str(exc)) from exc
        # Le driver Cassandra renvoie des datetimes naïfs exprimés en UTC.
        history = []
        for row in rows:
            item = dict(row._asdict())
            ts = item.get("snapshot_ts")
            if isinstance(ts, datetime) and ts.tzinfo is None:
                item["snapshot_ts"] = ts.replace(tzinfo=UTC)
            history.append(item)
        return history

    # --- KPI et statistiques ----------------------------------------------
    def kpis(self, filters: VehicleFilters) -> dict[str, Any]:
        where, args = filters.where()
        row = self._one(
            f"""SELECT count(*) AS total,
                count(*) FILTER (WHERE is_available) AS available,
                count(*) FILTER (WHERE is_disabled) AS disabled,
                count(*) FILTER (WHERE is_reserved) AS reserved,
                count(*) FILTER (WHERE battery_level = 'critical') AS critical,
                count(*) FILTER (WHERE battery_level = 'low') AS low,
                round(avg(battery_pct)::numeric, 2)::float AS avg_battery_pct,
                round(avg(range_km)::numeric, 2)::float AS avg_range_km,
                max(snapshot_ts) AS snapshot_ts
            FROM vehicles_current {where}""",
            args,
        ) or {}
        total = int(row.get("total") or 0)
        available = int(row.get("available") or 0)
        return {
            "total": total,
            "available": available,
            "available_pct": round(100 * available / total, 1) if total else None,
            "disabled": int(row.get("disabled") or 0),
            "reserved": int(row.get("reserved") or 0),
            "critical": int(row.get("critical") or 0),
            "low": int(row.get("low") or 0),
            "avg_battery_pct": row.get("avg_battery_pct"),
            "avg_range_km": row.get("avg_range_km"),
            "snapshot_ts": row.get("snapshot_ts"),
        }

    def _distribution(self, column: str, width: float, unit: str,
                      filters: VehicleFilters) -> list[dict[str, Any]]:
        where, args = filters.where(f"{column} IS NOT NULL")
        rows = self._query(
            f"SELECT LEAST(FLOOR({column} / %s), {BUCKET_COUNT - 1})::int AS bucket, count(*) AS count "
            f"FROM vehicles_current {where} GROUP BY 1 ORDER BY 1",
            [width, *args],
        )
        return fill_buckets(rows, width, unit)

    def battery_distribution(self, filters: VehicleFilters) -> list[dict[str, Any]]:
        return self._distribution("battery_pct", 10, "%", filters)

    def range_distribution(self, filters: VehicleFilters) -> list[dict[str, Any]]:
        return self._distribution("range_km", 10, "km", filters)

    def count_by(self, column: str, filters: VehicleFilters) -> list[dict[str, Any]]:
        if column not in {"status", "vehicle_type_id", "battery_level"}:
            raise ValueError(f"Colonne non autorisée : {column}")
        where, args = filters.where()
        return self._query(
            f"SELECT {column} AS key, count(*) AS count FROM vehicles_current {where} "
            "GROUP BY 1 ORDER BY 2 DESC",
            args,
        )

    def kpi_history(self, start: datetime | None, end: datetime | None, limit: int) -> list[dict]:
        end = end or datetime.now(UTC)
        start = start or end - timedelta(hours=24)
        rows = self._query(
            "SELECT * FROM (SELECT * FROM kpi_history WHERE snapshot_ts BETWEEN %s AND %s "
            "ORDER BY snapshot_ts DESC LIMIT %s) t ORDER BY snapshot_ts ASC",
            [start, end, limit],
        )
        return rows

    # --- méta ----------------------------------------------------------------
    def last_ingestion(self) -> dict[str, Any]:
        last = self._one(
            "SELECT started_at, status, vehicles_kept, error FROM ingestion_runs ORDER BY id DESC LIMIT 1")
        success = self._one(
            "SELECT finished_at FROM ingestion_runs WHERE status IN ('success', 'partial') "
            "ORDER BY id DESC LIMIT 1")
        success_at = success["finished_at"] if success else None
        age = (datetime.now(UTC) - success_at).total_seconds() if success_at else None
        return {
            "last_run_at": last["started_at"] if last else None,
            "last_run_status": last["status"] if last else None,
            "last_success_at": success_at,
            "vehicles_kept": last["vehicles_kept"] if last else None,
            "age_seconds": age,
            "error": last["error"] if last else None,
        }

    def current_weather(self) -> dict[str, Any] | None:
        return self._one(
            "SELECT observed_at, temperature_c, humidity_pct, precipitation_mm, wind_speed_kmh "
            "FROM weather_observations ORDER BY observed_at DESC LIMIT 1")

    def vehicle_types(self) -> list[dict[str, Any]]:
        return self._query(
            "SELECT vehicle_type_id, form_factor, propulsion_type, max_range_km "
            "FROM vehicle_types ORDER BY vehicle_type_id")
