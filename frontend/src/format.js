// Couleurs et libellés métier (seuils identiques au pipeline : 20 % / 40 %).

export const LEVELS = {
  critical: { label: 'Critique (< 20 %)', color: '#d62828' },
  low: { label: 'Faible (20–40 %)', color: '#f08c00' },
  ok: { label: 'Correct (≥ 40 %)', color: '#2b9348' },
  unknown: { label: 'Inconnu', color: '#868e96' },
}

export const STATUSES = {
  available: { label: 'Disponible', color: '#2b9348' },
  reserved: { label: 'Réservé', color: '#1c7ed6' },
  disabled: { label: 'Désactivé', color: '#495057' },
}

export function batteryLevel(pct) {
  if (pct === null || pct === undefined || Number.isNaN(pct)) return 'unknown'
  if (pct < 20) return 'critical'
  if (pct < 40) return 'low'
  return 'ok'
}

export const levelColor = (level) => (LEVELS[level] ?? LEVELS.unknown).color
export const levelLabel = (level) => (LEVELS[level] ?? LEVELS.unknown).label
export const statusLabel = (status) => STATUSES[status]?.label ?? status
export const statusColor = (status) => STATUSES[status]?.color ?? LEVELS.unknown.color

const numberFormat = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 1 })

export function fmtNumber(value, unit = '') {
  if (value === null || value === undefined) return '—'
  return `${numberFormat.format(value)}${unit ? ` ${unit}` : ''}`
}

export function fmtDateTime(value) {
  if (!value) return '—'
  return new Date(value).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'medium' })
}

export function fmtTime(value) {
  return new Date(value).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
}

export function fmtAge(seconds) {
  if (seconds === null || seconds === undefined) return '—'
  if (seconds < 60) return `il y a ${Math.round(seconds)} s`
  if (seconds < 3600) return `il y a ${Math.round(seconds / 60)} min`
  return `il y a ${Math.round(seconds / 3600)} h`
}
