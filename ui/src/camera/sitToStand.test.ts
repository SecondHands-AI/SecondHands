import { describe, expect, it } from 'vitest'
import { SitToStandCounter, type CounterEvent } from './sitToStand'

const SEATED = 0.3
const STANDING = 1.0

/** Feed `drop` values at 30 fps from `t0`; returns the events and the end time. */
function feed(counter: SitToStandCounter, values: number[], t0 = 0) {
  const events: CounterEvent[] = []
  let t = t0
  for (const value of values) { events.push(...counter.push(value, t)); t += 1000 / 30 }
  return { events, t }
}

const hold = (value: number, ms: number) => Array.from({ length: Math.round(ms * 30 / 1000) }, () => value)
const ramp = (from: number, to: number, ms: number) => {
  const n = Math.round(ms * 30 / 1000)
  return Array.from({ length: n }, (_, i) => from + (to - from) * (i + 1) / n)
}
const rep = () => [...ramp(SEATED, STANDING, 600), ...hold(STANDING, 400), ...ramp(STANDING, SEATED, 600), ...hold(SEATED, 500)]

describe('SitToStandCounter', () => {
  it('counts five stands and five full reps', () => {
    const counter = new SitToStandCounter('s')
    const { events } = feed(counter, [...hold(SEATED, 500), ...rep(), ...rep(), ...rep(), ...rep(), ...rep()])
    expect(counter.stands).toBe(5)
    expect(events.filter(e => e.type === 'stand').map(e => e.rep)).toEqual([1, 2, 3, 4, 5])
    expect(events.filter(e => e.type === 'rep_event')).toHaveLength(5)
    expect(counter.state).toBe('seated')
    const total = counter.totalSeconds(5)!
    expect(total).toBeGreaterThan(8)
    expect(total).toBeLessThan(10)
    expect(counter.transitions).toHaveLength(5)
  })

  it('does not count a half rise and reports a shallow attempt', () => {
    const counter = new SitToStandCounter('s')
    const { events } = feed(counter, [...hold(SEATED, 500), ...ramp(SEATED, 0.62, 400), ...hold(0.62, 300), ...ramp(0.62, SEATED, 400), ...hold(SEATED, 400)])
    expect(counter.stands).toBe(0)
    expect(events.some(e => e.type === 'shallow_attempt')).toBe(true)
  })

  it('ignores jitter around a threshold thanks to hysteresis', () => {
    const counter = new SitToStandCounter('s')
    const jitter = Array.from({ length: 60 }, (_, i) => (i % 2 ? 0.48 : 0.55))
    feed(counter, [...hold(SEATED, 500), ...jitter])
    expect(counter.state).toBe('seated')
    expect(counter.stands).toBe(0)
  })

  it('does not count starting on your feet, only the first rise from the chair', () => {
    const counter = new SitToStandCounter('s')
    feed(counter, [...hold(STANDING, 500), ...ramp(STANDING, SEATED, 600), ...hold(SEATED, 500), ...rep()])
    expect(counter.stands).toBe(1)
  })

  it('skips frames without a person', () => {
    const counter = new SitToStandCounter('s')
    expect(counter.push(null, 0)).toEqual([])
    expect(counter.state).toBe('idle')
  })

  it('rejects inverted thresholds', () => {
    expect(() => new SitToStandCounter('s', { seated_drop: 0.7, standing_drop: 0.6, hysteresis: 0.08, min_phase_ms: 100 })).toThrow()
  })
})
