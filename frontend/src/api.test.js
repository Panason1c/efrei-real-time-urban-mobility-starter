import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, buildQuery, filtersToParams, getJson, loadDashboard } from './api.js'
import { DEFAULT_FILTERS } from './components/Filters.jsx'

const jsonResponse = (body, status = 200) => ({
  ok: status < 400, status, statusText: 'KO', json: () => Promise.resolve(body),
})

afterEach(() => vi.unstubAllGlobals())

describe('buildQuery', () => {
  it('ignore les valeurs vides', () => {
    expect(buildQuery({ battery_max: '20', available: '', status: null, x: undefined, limit: 5 }))
      .toBe('?battery_max=20&limit=5')
    expect(buildQuery()).toBe('')
  })

  it('retire la période des paramètres API', () => {
    expect(filtersToParams({ ...DEFAULT_FILTERS, battery_max: '20' })).not.toHaveProperty('period')
  })
})

describe('getJson', () => {
  it('renvoie le JSON', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ total: 1 }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(getJson('/kpis', { battery_max: 20 })).resolves.toEqual({ total: 1 })
    expect(fetchMock).toHaveBeenCalledWith('/api/kpis?battery_max=20')
  })

  it('remonte le détail des erreurs', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ detail: 'battery_min doit être <= battery_max' }, 422)))
    const error = await getJson('/vehicles').catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.status).toBe(422)
    expect(error.message).toBe('422 – battery_min doit être <= battery_max')
  })

  it('gère un corps non JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status: 503, statusText: 'Service Unavailable', json: () => Promise.reject(new Error('html')),
    }))
    await expect(getJson('/kpis')).rejects.toThrow('503 – Service Unavailable')
  })
})

describe('loadDashboard', () => {
  it('appelle tous les endpoints avec les filtres et la période', async () => {
    const fetchMock = vi.fn((url) => Promise.resolve(
      url.startsWith('/api/weather') ? jsonResponse({}, 404) : jsonResponse({ url })))
    vi.stubGlobal('fetch', fetchMock)
    const now = new Date('2026-12-06T10:00:00Z')
    const data = await loadDashboard({ ...DEFAULT_FILTERS, battery_max: '20', period: 6 }, now)

    const urls = fetchMock.mock.calls.map(([url]) => url)
    expect(urls).toContain('/api/kpis?battery_max=20')
    expect(urls).toContain('/api/vehicles?battery_max=20&limit=10000')
    expect(urls).toContain(`/api/history/kpis?from=${encodeURIComponent('2026-12-06T04:00:00.000Z')}&limit=5000`)
    expect(data.weather).toBeNull()
    expect(data.kpis.url).toBe('/api/kpis?battery_max=20')
  })
})
