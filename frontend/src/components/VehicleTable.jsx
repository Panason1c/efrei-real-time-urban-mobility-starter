import { fmtDateTime, fmtNumber, levelColor, statusLabel } from '../format.js'

const MAX_ROWS = 50

/** Liste des véhicules (triés par batterie croissante par l'API) : utile pour le cas « < 20 % ». */
export default function VehicleTable({ vehicles, total }) {
  const rows = vehicles.slice(0, MAX_ROWS)
  return (
    <section className="table-card" aria-label="Liste des véhicules">
      <h2>Véhicules à batterie la plus faible ({fmtNumber(total)} au total)</h2>
      <div className="table-scroll">
        <table>
          <thead>
            <tr><th>Identifiant</th><th>Batterie</th><th>Autonomie</th><th>Statut</th><th>Dernière remontée</th></tr>
          </thead>
          <tbody>
            {rows.map((v) => (
              <tr key={v.bike_id}>
                <td className="mono">{v.bike_id.slice(0, 8)}…</td>
                <td><span className="pill" style={{ background: levelColor(v.battery_level) }}>{fmtNumber(v.battery_pct, '%')}</span></td>
                <td>{fmtNumber(v.range_km, 'km')}</td>
                <td>{statusLabel(v.status)}</td>
                <td>{fmtDateTime(v.last_reported)}</td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={5}>Aucun véhicule ne correspond aux filtres</td></tr>}
          </tbody>
        </table>
      </div>
      {total > MAX_ROWS && <p className="hint">{MAX_ROWS} premiers affichés – tous sont visibles sur la carte.</p>}
    </section>
  )
}
