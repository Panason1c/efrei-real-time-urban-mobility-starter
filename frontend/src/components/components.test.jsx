import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { DASHBOARD, KPIS, VEHICLE } from '../testData.js'
import Charts from './Charts.jsx'
import Filters, { CRITICAL_FILTERS, DEFAULT_FILTERS } from './Filters.jsx'
import Header from './Header.jsx'
import KpiCards from './KpiCards.jsx'
import VehicleMap, { VehicleDetails } from './VehicleMap.jsx'
import VehicleTable from './VehicleTable.jsx'

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }) => <div data-testid="map">{children}</div>,
  TileLayer: () => null,
  CircleMarker: ({ children, pathOptions }) => <div data-testid="marker" data-color={pathOptions.color}>{children}</div>,
  Popup: ({ children }) => <div data-testid="popup">{children}</div>,
}))

describe('KpiCards', () => {
  it('affiche les 8 indicateurs', () => {
    render(<KpiCards kpis={KPIS} />)
    expect(screen.getAllByRole('article')).toHaveLength(8)
    const critical = screen.getByText('Critiques (< 20 %)').closest('article')
    expect(within(critical).getByText('483')).toBeInTheDocument()
    expect(screen.getByText('53,7 %')).toBeInTheDocument()
    expect(screen.getByText('39,4 km')).toBeInTheDocument()
  })
})

describe('Filters', () => {
  it('raccourci « Batterie < 20 % » appliqué immédiatement', async () => {
    const onChange = vi.fn()
    render(<Filters value={{ ...DEFAULT_FILTERS, period: 6 }} onChange={onChange} />)
    await userEvent.click(screen.getByRole('button', { name: 'Batterie < 20 %' }))
    expect(onChange).toHaveBeenCalledWith({ ...CRITICAL_FILTERS, period: 6 })
  })

  it('réinitialise les filtres', async () => {
    const onChange = vi.fn()
    render(<Filters value={CRITICAL_FILTERS} onChange={onChange} />)
    expect(screen.getByRole('button', { name: 'Batterie < 20 %' })).toHaveClass('active')
    await userEvent.click(screen.getByRole('button', { name: 'Réinitialiser' }))
    expect(onChange).toHaveBeenCalledWith(DEFAULT_FILTERS)
  })

  it('applique le formulaire', async () => {
    const onChange = vi.fn()
    render(<Filters value={DEFAULT_FILTERS} onChange={onChange}
      vehicleTypes={[{ vehicle_type_id: 'dott_bicycle', form_factor: 'bicycle' }, { vehicle_type_id: 'x' }]} />)
    await userEvent.type(screen.getByLabelText('Batterie min (%)'), '10')
    await userEvent.type(screen.getByLabelText('Autonomie min (km)'), '5')
    await userEvent.selectOptions(screen.getByLabelText('Disponibilité'), 'true')
    await userEvent.selectOptions(screen.getByLabelText('Statut'), 'reserved')
    await userEvent.selectOptions(screen.getByLabelText('Type de véhicule'), 'dott_bicycle (bicycle)')
    await userEvent.selectOptions(screen.getByLabelText('Période (historique)'), '168')
    await userEvent.type(screen.getByLabelText('Batterie max (%)'), '50')
    expect(onChange).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Appliquer' }))
    expect(onChange).toHaveBeenCalledWith({
      battery_min: '10', battery_max: '50', range_min: '5', available: 'true',
      status: 'reserved', vehicle_type: 'dott_bicycle', period: 168,
    })
  })
})

describe('Header', () => {
  it('affiche la dernière ingestion, la météo et les actions', async () => {
    const onRefresh = vi.fn()
    const onToggleAuto = vi.fn()
    render(<Header ingestion={DASHBOARD.ingestion} weather={DASHBOARD.weather} autoRefresh
      onRefresh={onRefresh} onToggleAuto={onToggleAuto} loading={false} />)
    expect(screen.getByTestId('ingestion')).toHaveTextContent('il y a 1 min · success')
    expect(screen.getByTestId('ingestion')).not.toHaveClass('ingestion--stale')
    expect(screen.getByTestId('weather')).toHaveTextContent('3,9 °C')
    await userEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    await userEvent.click(screen.getByRole('checkbox'))
    expect(onRefresh).toHaveBeenCalled()
    expect(onToggleAuto).toHaveBeenCalled()
  })

  it('signale une ingestion trop ancienne', () => {
    render(<Header ingestion={{ ...DASHBOARD.ingestion, age_seconds: 3600 }} loading />)
    expect(screen.getByTestId('ingestion')).toHaveClass('ingestion--stale')
    expect(screen.getByRole('button', { name: 'Chargement…' })).toBeDisabled()
    expect(screen.queryByTestId('weather')).not.toBeInTheDocument()
  })

  it('supporte l\'absence de données', () => {
    render(<Header />)
    expect(screen.getByTestId('ingestion')).toHaveTextContent('—')
  })
})

describe('VehicleMap', () => {
  it('un marqueur coloré par véhicule avec fiche de détail', () => {
    render(<VehicleMap vehicles={[VEHICLE, { ...VEHICLE, bike_id: 'b2', battery_level: 'ok' }]} />)
    const markers = screen.getAllByTestId('marker')
    expect(markers).toHaveLength(2)
    expect(markers[0]).toHaveAttribute('data-color', '#d62828')
    expect(markers[1]).toHaveAttribute('data-color', '#2b9348')
    expect(screen.getByText('Carte des véhicules (2)')).toBeInTheDocument()
  })

  it('fiche de détail', () => {
    render(<VehicleDetails vehicle={{ ...VEHICLE, last_reported: null }} />)
    expect(screen.getByText(VEHICLE.bike_id)).toBeInTheDocument()
    expect(screen.getByText('9 %')).toBeInTheDocument()
    expect(screen.getByText('48.86167, 2.34151')).toBeInTheDocument()
    expect(screen.getByText('Disponible')).toBeInTheDocument()
  })
})

describe('VehicleTable', () => {
  it('liste limitée à 50 lignes', () => {
    const vehicles = Array.from({ length: 60 }, (_, i) => ({ ...VEHICLE, bike_id: `bike-${String(i).padStart(4, '0')}` }))
    render(<VehicleTable vehicles={vehicles} total={483} />)
    expect(screen.getAllByRole('row')).toHaveLength(51)
    expect(screen.getByText(/50 premiers affichés/)).toBeInTheDocument()
  })

  it('message si aucun véhicule', () => {
    render(<VehicleTable vehicles={[]} total={0} />)
    expect(screen.getByText('Aucun véhicule ne correspond aux filtres')).toBeInTheDocument()
  })
})

describe('Charts', () => {
  it('affiche les 7 graphiques', () => {
    render(<Charts {...DASHBOARD} />)
    expect(screen.getAllByRole('figure')).toHaveLength(7)
    expect(screen.queryByText('Aucune donnée')).not.toBeInTheDocument()
  })

  it('indique les graphiques sans données', () => {
    render(<Charts battery={[]} range={[{ label: 'x', min: 0, max: 10, count: 0 }]} status={[]} levels={[]} history={[]} />)
    expect(screen.getAllByText('Aucune donnée')).toHaveLength(7)
  })
})
