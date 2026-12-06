import { useEffect, useState } from 'react'

export const DEFAULT_FILTERS = {
  battery_min: '',
  battery_max: '',
  range_min: '',
  available: '',
  status: '',
  vehicle_type: '',
  period: 24,
}

export const CRITICAL_FILTERS = { ...DEFAULT_FILTERS, battery_max: '20' }

const PERIODS = [
  { value: 6, label: '6 dernières heures' },
  { value: 24, label: '24 dernières heures' },
  { value: 72, label: '3 derniers jours' },
  { value: 168, label: '7 derniers jours' },
]

/** Formulaire de filtres : les modifications sont appliquées via « Appliquer » ou les raccourcis. */
export default function Filters({ value, onChange, vehicleTypes = [] }) {
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])

  const set = (key) => (event) => setDraft({ ...draft, [key]: event.target.value })
  const submit = (event) => {
    event.preventDefault()
    onChange({ ...draft, period: Number(draft.period) })
  }
  const criticalActive = value.battery_max === '20' && value.battery_min === ''

  return (
    <form className="filters" onSubmit={submit} aria-label="Filtres">
      <div className="filters__quick">
        <button type="button" className={criticalActive ? 'btn btn--danger active' : 'btn btn--danger'}
          onClick={() => onChange({ ...CRITICAL_FILTERS, period: value.period })}>
          Batterie &lt; 20 %
        </button>
        <button type="button" className="btn" onClick={() => onChange({ ...DEFAULT_FILTERS, period: value.period })}>
          Réinitialiser
        </button>
      </div>

      <label>Batterie min (%)
        <input type="number" min="0" max="100" value={draft.battery_min} onChange={set('battery_min')} />
      </label>
      <label>Batterie max (%)
        <input type="number" min="0" max="100" value={draft.battery_max} onChange={set('battery_max')} />
      </label>
      <label>Autonomie min (km)
        <input type="number" min="0" value={draft.range_min} onChange={set('range_min')} />
      </label>
      <label>Disponibilité
        <select value={draft.available} onChange={set('available')}>
          <option value="">Toutes</option>
          <option value="true">Disponibles</option>
          <option value="false">Indisponibles</option>
        </select>
      </label>
      <label>Statut
        <select value={draft.status} onChange={set('status')}>
          <option value="">Tous</option>
          <option value="available">Disponible</option>
          <option value="reserved">Réservé</option>
          <option value="disabled">Désactivé</option>
        </select>
      </label>
      <label>Type de véhicule
        <select value={draft.vehicle_type} onChange={set('vehicle_type')}>
          <option value="">Tous</option>
          {vehicleTypes.map((t) => (
            <option key={t.vehicle_type_id} value={t.vehicle_type_id}>
              {t.vehicle_type_id}{t.form_factor ? ` (${t.form_factor})` : ''}
            </option>
          ))}
        </select>
      </label>
      <label>Période (historique)
        <select value={draft.period} onChange={set('period')}>
          {PERIODS.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
        </select>
      </label>
      <button type="submit" className="btn btn--primary">Appliquer</button>
    </form>
  )
}
