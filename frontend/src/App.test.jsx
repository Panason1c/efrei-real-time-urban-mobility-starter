import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import * as api from './api.js'
import App, { REFRESH_MS } from './App.jsx'
import { DASHBOARD } from './testData.js'

vi.mock('./components/VehicleMap.jsx', () => ({
  default: ({ vehicles }) => <div data-testid="map">{vehicles.length} véhicules</div>,
}))

beforeEach(() => {
  vi.spyOn(api, 'loadDashboard').mockResolvedValue(DASHBOARD)
  vi.spyOn(api, 'getJson').mockResolvedValue([{ vehicle_type_id: 'dott_bicycle' }])
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('App', () => {
  it('charge et affiche le dashboard', async () => {
    render(<App />)
    expect(screen.getByText('Chargement des données…')).toBeInTheDocument()
    // séparateur de milliers fr-FR = espace insécable : on compare sans les espaces
    expect(await screen.findByText((text) => text.replace(/\s/g, '') === '5309')).toBeInTheDocument()
    expect(screen.getByTestId('map')).toHaveTextContent('1 véhicules')
    expect(screen.getAllByRole('figure')).toHaveLength(7)
    expect(await screen.findByRole('option', { name: 'dott_bicycle' })).toBeInTheDocument()
  })

  it('recharge avec le filtre critique', async () => {
    render(<App />)
    await screen.findByTestId('map')
    await userEvent.click(screen.getByRole('button', { name: 'Batterie < 20 %' }))
    await waitFor(() => expect(api.loadDashboard).toHaveBeenLastCalledWith(
      expect.objectContaining({ battery_max: '20' })))
  })

  it('affiche les erreurs de l\'API', async () => {
    api.loadDashboard.mockRejectedValue(new Error('503 – Service temporairement indisponible'))
    api.getJson.mockRejectedValue(new Error('down'))
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('503 – Service temporairement indisponible')
    expect(screen.queryByText('Chargement des données…')).not.toBeInTheDocument()
  })

  it('actualisation automatique toutes les 60 s, désactivable', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    render(<App />)
    await screen.findByTestId('map')
    const calls = api.loadDashboard.mock.calls.length
    await act(() => vi.advanceTimersByTimeAsync(REFRESH_MS))
    expect(api.loadDashboard.mock.calls.length).toBe(calls + 1)

    await act(async () => screen.getByRole('checkbox').click())
    await act(() => vi.advanceTimersByTimeAsync(REFRESH_MS * 2))
    expect(api.loadDashboard.mock.calls.length).toBe(calls + 1)
  })
})
