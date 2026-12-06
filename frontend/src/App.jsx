import { useCallback, useEffect, useState } from 'react'

import { getJson, loadDashboard } from './api.js'
import Charts from './components/Charts.jsx'
import Filters, { DEFAULT_FILTERS } from './components/Filters.jsx'
import Header from './components/Header.jsx'
import KpiCards from './components/KpiCards.jsx'
import VehicleMap from './components/VehicleMap.jsx'
import VehicleTable from './components/VehicleTable.jsx'

export const REFRESH_MS = 60_000

export default function App() {
  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [data, setData] = useState(null)
  const [vehicleTypes, setVehicleTypes] = useState([])
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [autoRefresh, setAutoRefresh] = useState(true)

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      setData(await loadDashboard(filters))
      setError(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => { refresh() }, [refresh])

  useEffect(() => {
    if (!autoRefresh) return undefined
    const timer = setInterval(refresh, REFRESH_MS)
    return () => clearInterval(timer)
  }, [autoRefresh, refresh])

  useEffect(() => {
    getJson('/vehicle-types').then(setVehicleTypes).catch(() => setVehicleTypes([]))
  }, [])

  return (
    <div className="app">
      <Header ingestion={data?.ingestion} weather={data?.weather} autoRefresh={autoRefresh}
        onToggleAuto={() => setAutoRefresh((v) => !v)} onRefresh={refresh} loading={loading} />
      <Filters value={filters} onChange={setFilters} vehicleTypes={vehicleTypes} />
      {error && <div role="alert" className="error">Impossible de charger les données : {error}</div>}
      {data ? (
        <main>
          <KpiCards kpis={data.kpis} />
          <div className="grid-2">
            <VehicleMap vehicles={data.vehicles.items} />
            <VehicleTable vehicles={data.vehicles.items} total={data.vehicles.total} />
          </div>
          <Charts battery={data.battery} range={data.range} status={data.status}
            levels={data.levels} history={data.history} />
          <p className="hint">
            Les courbes d'évolution portent sur toute la flotte ; les autres indicateurs respectent les filtres.
            « Disponible » = ni désactivé ni réservé (estimation à partir du flux GBFS).
          </p>
        </main>
      ) : !error && <p className="loading">Chargement des données…</p>}
    </div>
  )
}
