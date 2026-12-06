import { CircleMarker, MapContainer, Popup, TileLayer } from 'react-leaflet'

import { fmtDateTime, fmtNumber, levelColor, LEVELS, statusLabel } from '../format.js'

const PARIS = [48.8566, 2.3522]

export function VehicleDetails({ vehicle }) {
  return (
    <dl className="vehicle-details">
      <dt>Identifiant</dt><dd>{vehicle.bike_id}</dd>
      <dt>Type</dt><dd>{vehicle.vehicle_type_id}</dd>
      <dt>Batterie</dt><dd style={{ color: levelColor(vehicle.battery_level) }}>{fmtNumber(vehicle.battery_pct, '%')}</dd>
      <dt>Autonomie</dt><dd>{fmtNumber(vehicle.range_km, 'km')}</dd>
      <dt>Statut</dt><dd>{statusLabel(vehicle.status)}</dd>
      <dt>Position</dt><dd>{vehicle.lat.toFixed(5)}, {vehicle.lon.toFixed(5)}</dd>
      <dt>Dernière remontée</dt><dd>{fmtDateTime(vehicle.last_reported)}</dd>
    </dl>
  )
}

/** Carte des véhicules (rendu canvas pour afficher ~5 000 points), couleur selon la batterie. */
export default function VehicleMap({ vehicles }) {
  return (
    <section className="map-card" aria-label="Carte des véhicules">
      <div className="map-card__header">
        <h2>Carte des véhicules ({vehicles.length})</h2>
        <ul className="legend">
          {['critical', 'low', 'ok'].map((level) => (
            <li key={level}><span className="dot" style={{ background: LEVELS[level].color }} />{LEVELS[level].label}</li>
          ))}
        </ul>
      </div>
      <MapContainer center={PARIS} zoom={12} preferCanvas className="map">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {vehicles.map((v) => (
          <CircleMarker key={v.bike_id} center={[v.lat, v.lon]} radius={4}
            pathOptions={{ color: levelColor(v.battery_level), fillOpacity: 0.8, weight: 1 }}>
            <Popup><VehicleDetails vehicle={v} /></Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </section>
  )
}
