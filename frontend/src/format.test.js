import { describe, expect, it } from 'vitest'

import {
  batteryLevel, fmtAge, fmtDateTime, fmtNumber, fmtTime, levelColor, levelLabel, statusColor, statusLabel,
} from './format.js'

describe('batteryLevel', () => {
  it.each([
    [null, 'unknown'], [undefined, 'unknown'], [Number.NaN, 'unknown'],
    [0, 'critical'], [19.9, 'critical'], [20, 'low'], [39.9, 'low'], [40, 'ok'], [100, 'ok'],
  ])('%s -> %s', (pct, expected) => expect(batteryLevel(pct)).toBe(expected))
})

describe('libellés et couleurs', () => {
  it('niveaux de batterie : rouge / orange / vert', () => {
    expect(levelColor('critical')).toBe('#d62828')
    expect(levelColor('low')).toBe('#f08c00')
    expect(levelColor('ok')).toBe('#2b9348')
    expect(levelColor('???')).toBe('#868e96')
    expect(levelLabel('critical')).toMatch(/Critique/)
    expect(levelLabel('???')).toBe('Inconnu')
  })

  it('statuts', () => {
    expect(statusLabel('reserved')).toBe('Réservé')
    expect(statusLabel('other')).toBe('other')
    expect(statusColor('disabled')).toBe('#495057')
    expect(statusColor('other')).toBe('#868e96')
  })
})

describe('formatage', () => {
  it('nombres', () => {
    expect(fmtNumber(null)).toBe('—')
    expect(fmtNumber(53.72, '%')).toBe('53,7 %')
    expect(fmtNumber(5309).replace(/\s/g, ' ')).toBe('5 309')
  })

  it('dates', () => {
    expect(fmtDateTime(null)).toBe('—')
    expect(fmtDateTime('2026-12-06T09:20:47Z')).toMatch(/06\/12\/2026/)
    expect(fmtTime('2026-12-06T09:20:47Z')).toMatch(/^\d{2}:\d{2}$/)
  })

  it('âge', () => {
    expect(fmtAge(null)).toBe('—')
    expect(fmtAge(42)).toBe('il y a 42 s')
    expect(fmtAge(300)).toBe('il y a 5 min')
    expect(fmtAge(7200)).toBe('il y a 2 h')
  })
})
