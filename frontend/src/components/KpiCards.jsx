import { fmtNumber } from '../format.js'

/** Les 8 indicateurs du cahier des charges, calculés par l'API sur le dernier snapshot filtré. */
export default function KpiCards({ kpis }) {
  const cards = [
    { label: 'Véhicules', value: fmtNumber(kpis.total) },
    { label: 'Disponibles', value: fmtNumber(kpis.available), tone: 'ok' },
    { label: 'Taux de disponibilité', value: fmtNumber(kpis.available_pct, '%') },
    { label: 'Batterie moyenne', value: fmtNumber(kpis.avg_battery_pct, '%') },
    { label: 'Critiques (< 20 %)', value: fmtNumber(kpis.critical), tone: 'critical' },
    { label: 'Désactivés', value: fmtNumber(kpis.disabled), tone: 'muted' },
    { label: 'Réservés', value: fmtNumber(kpis.reserved), tone: 'info' },
    { label: 'Autonomie moyenne', value: fmtNumber(kpis.avg_range_km, 'km') },
  ]
  return (
    <section className="kpis" aria-label="Indicateurs">
      {cards.map((card) => (
        <article key={card.label} className={`kpi ${card.tone ? `kpi--${card.tone}` : ''}`}>
          <span className="kpi__label">{card.label}</span>
          <strong className="kpi__value">{card.value}</strong>
        </article>
      ))}
    </section>
  )
}
