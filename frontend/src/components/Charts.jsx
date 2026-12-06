import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'

import { batteryLevel, fmtTime, levelColor, levelLabel, statusColor, statusLabel } from '../format.js'

function ChartCard({ title, children, empty }) {
  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      {empty ? <p className="chart__empty">Aucune donnée</p> : (
        <ResponsiveContainer width="100%" height={240}>{children}</ResponsiveContainer>
      )}
    </figure>
  )
}

function Distribution({ title, data, colorOf, fill }) {
  return (
    <ChartCard title={title} empty={!data.some((b) => b.count > 0)}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="label" fontSize={11} interval={0} angle={-30} textAnchor="end" height={50} />
        <YAxis fontSize={11} />
        <Tooltip />
        <Bar dataKey="count" name="Véhicules" fill={fill}>
          {colorOf && data.map((b) => <Cell key={b.label} fill={colorOf(b)} />)}
        </Bar>
      </BarChart>
    </ChartCard>
  )
}

function Breakdown({ title, data, colorOf, labelOf }) {
  const rows = data.map((d) => ({ ...d, name: labelOf(d.key) }))
  return (
    <ChartCard title={title} empty={rows.length === 0}>
      <PieChart>
        <Pie data={rows} dataKey="count" nameKey="name" innerRadius={50} outerRadius={85} paddingAngle={2}>
          {rows.map((d) => <Cell key={d.key} fill={colorOf(d.key)} />)}
        </Pie>
        <Tooltip />
        <Legend />
      </PieChart>
    </ChartCard>
  )
}

function Evolution({ title, data, lines, rightAxis }) {
  return (
    <ChartCard title={title} empty={data.length === 0}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="time" fontSize={11} minTickGap={30} />
        <YAxis yAxisId="left" fontSize={11} domain={['auto', 'auto']} />
        {rightAxis && <YAxis yAxisId="right" orientation="right" fontSize={11} domain={['auto', 'auto']} />}
        <Tooltip />
        <Legend />
        {lines.map((l) => (
          <Line key={l.key} yAxisId={l.axis ?? 'left'} type="monotone" dataKey={l.key} name={l.name}
            stroke={l.color} dot={false} strokeWidth={2} />
        ))}
      </LineChart>
    </ChartCard>
  )
}

/** Les 7 graphiques : 2 distributions, 2 répartitions, 3 évolutions (historique kpi_history). */
export default function Charts({ battery, range, status, levels, history }) {
  const timeline = history.map((p) => ({ ...p, time: fmtTime(p.snapshot_ts) }))
  return (
    <section className="charts" aria-label="Graphiques">
      <Distribution title="Répartition des niveaux de batterie" data={battery}
        colorOf={(b) => levelColor(batteryLevel(b.min))} />
      <Distribution title="Distribution des autonomies" data={range} fill="#1c7ed6" />
      <Breakdown title="Répartition des statuts" data={status} colorOf={statusColor} labelOf={statusLabel} />
      <Breakdown title="Véhicules par niveau de batterie" data={levels} colorOf={levelColor} labelOf={levelLabel} />
      <Evolution title="Évolution de la batterie moyenne (%)" data={timeline}
        lines={[{ key: 'avg_battery_pct', name: 'Batterie moyenne (%)', color: '#2b9348' }]} />
      <Evolution title="Évolution du nombre de véhicules critiques" data={timeline}
        lines={[{ key: 'critical', name: 'Critiques (< 20 %)', color: '#d62828' }]} />
      <Evolution title="Météo et flotte disponible" data={timeline} rightAxis
        lines={[
          { key: 'available', name: 'Disponibles', color: '#1c7ed6' },
          { key: 'temperature_c', name: 'Température (°C)', color: '#f08c00', axis: 'right' },
        ]} />
    </section>
  )
}
