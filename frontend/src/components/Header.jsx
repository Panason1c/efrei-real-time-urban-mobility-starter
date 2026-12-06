import { fmtAge, fmtDateTime, fmtNumber } from '../format.js'

export default function Header({ ingestion, weather, autoRefresh, onToggleAuto, onRefresh, loading }) {
  const stale = ingestion?.age_seconds > 900
  return (
    <header className="header">
      <div>
        <h1>Urban Mobility Intelligence</h1>
        <p className="subtitle">Flotte Dott – Paris · supervision opérationnelle</p>
      </div>
      <div className="header__meta">
        <div className={`ingestion ${stale ? 'ingestion--stale' : ''}`} data-testid="ingestion">
          <span>Dernière ingestion : <strong>{fmtDateTime(ingestion?.last_success_at)}</strong></span>
          <span>{fmtAge(ingestion?.age_seconds)} · {ingestion?.last_run_status ?? '—'}</span>
        </div>
        {weather && (
          <div className="weather" data-testid="weather">
            {fmtNumber(weather.temperature_c, '°C')} · {fmtNumber(weather.precipitation_mm, 'mm')} ·
            vent {fmtNumber(weather.wind_speed_kmh, 'km/h')}
          </div>
        )}
        <label className="toggle">
          <input type="checkbox" checked={autoRefresh} onChange={onToggleAuto} /> Auto (60 s)
        </label>
        <button type="button" className="btn btn--primary" onClick={onRefresh} disabled={loading}>
          {loading ? 'Chargement…' : 'Actualiser'}
        </button>
      </div>
    </header>
  )
}
