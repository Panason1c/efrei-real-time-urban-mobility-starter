// Jeux de données de test (fixtures) partagés par les tests des composants.
export const VEHICLE = {
  bike_id: '0a4a75a4-6d68-447f-b719-b32c968f952c',
  vehicle_type_id: 'dott_bicycle',
  lat: 48.861673,
  lon: 2.341508,
  battery_pct: 9,
  range_km: 3.26,
  is_disabled: false,
  is_reserved: false,
  is_available: true,
  status: 'available',
  battery_level: 'critical',
  last_reported: '2026-12-06T09:08:51Z',
  snapshot_ts: '2026-12-06T09:20:44Z',
}

export const KPIS = {
  total: 5309, available: 5000, available_pct: 94.2, disabled: 200, reserved: 109,
  critical: 483, low: 1382, avg_battery_pct: 53.72, avg_range_km: 39.43, snapshot_ts: '2026-12-06T09:20:44Z',
}

const bucket = (i, count) => ({ label: `${i * 10}-${i * 10 + 10}`, min: i * 10, max: i * 10 + 10, count })

export const DASHBOARD = {
  kpis: KPIS,
  vehicles: { total: 1, limit: 10000, offset: 0, items: [VEHICLE] },
  battery: [bucket(0, 26), bucket(1, 457), bucket(2, 0)],
  range: [bucket(0, 342), bucket(1, 0)],
  status: [{ key: 'available', count: 5000 }, { key: 'disabled', count: 200 }],
  levels: [{ key: 'ok', count: 3444 }, { key: 'critical', count: 483 }],
  history: [
    { snapshot_ts: '2026-12-06T09:10:00Z', total: 5304, available: 5304, disabled: 0, reserved: 0,
      critical: 481, low: 1378, avg_battery_pct: 53.73, avg_range_km: 39.4, temperature_c: 3.9, precipitation_mm: 0 },
  ],
  ingestion: { last_run_at: '2026-12-06T09:20:44Z', last_run_status: 'success',
    last_success_at: '2026-12-06T09:20:47Z', vehicles_kept: 5309, age_seconds: 75, error: null },
  weather: { observed_at: '2026-12-06T09:15:00Z', temperature_c: 3.9, humidity_pct: 80,
    precipitation_mm: 0, wind_speed_kmh: 8.1 },
}
