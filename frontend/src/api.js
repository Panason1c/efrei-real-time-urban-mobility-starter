// Client de l'API FastAPI. Chemins relatifs : /api est relayé par Vite (dev) ou nginx (prod).

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.status = status
  }
}

/** Construit la query string en ignorant les valeurs vides (null, undefined, ''). */
export function buildQuery(params = {}) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== '') search.append(key, String(value))
  }
  const query = search.toString()
  return query ? `?${query}` : ''
}

/** Filtres du dashboard -> paramètres de l'API (le filtre "period" ne concerne que l'historique). */
export function filtersToParams(filters) {
  const { period: _period, ...params } = filters
  return params
}

export async function getJson(path, params) {
  const response = await fetch(`/api${path}${buildQuery(params)}`)
  if (!response.ok) {
    let detail = response.statusText
    try {
      detail = (await response.json()).detail ?? detail
    } catch {
      // corps non JSON : on garde le statut HTTP
    }
    throw new ApiError(`${response.status} – ${detail}`, response.status)
  }
  return response.json()
}

/** Charge en parallèle toutes les données du dashboard. */
export async function loadDashboard(filters, now = new Date()) {
  const params = filtersToParams(filters)
  const from = new Date(now.getTime() - filters.period * 3600 * 1000).toISOString()
  const [kpis, vehicles, battery, range, status, levels, history, ingestion, weather] = await Promise.all([
    getJson('/kpis', params),
    getJson('/vehicles', { ...params, limit: 10000 }),
    getJson('/stats/battery-distribution', params),
    getJson('/stats/range-distribution', params),
    getJson('/stats/status', params),
    getJson('/stats/battery-levels', params),
    getJson('/history/kpis', { from, limit: 5000 }),
    getJson('/meta/last-ingestion'),
    getJson('/weather/current').catch(() => null),
  ])
  return { kpis, vehicles, battery, range, status, levels, history, ingestion, weather }
}
