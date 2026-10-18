/**
 * A small sit-to-stand counter for camera mode, a simplified TypeScript version of the
 * service's `SitToStandCounter` (`src/secondhands/analysis/reps.py`). It reads the leg
 * drop (knee midpoint below hip midpoint in torso lengths, see `coco.legDrop`): low when
 * seated, high when standing. Thresholds are the 5xSTS ones from `/api/protocols`, with
 * hysteresis on leaving each state and a minimum time before any change is accepted.
 *
 * It returns the same event messages the service sends (`phase`, `stand`, `rep_event`,
 * `shallow_attempt`), so the tracker UI shows them unchanged.
 */

export interface SitToStandThresholds {
  seated_drop: number
  standing_drop: number
  hysteresis: number
  min_phase_ms: number
}

export const FIVE_XSTS_THRESHOLDS: SitToStandThresholds = {
  seated_drop: 0.5, standing_drop: 0.65, hysteresis: 0.08, min_phase_ms: 100,
}

export type Phase = 'idle' | 'seated' | 'rising' | 'standing' | 'sitting'

export type CounterEvent = Record<string, unknown> & { type: string }

export interface Transition { rep: number; sit_to_stand_ms: number; stand_to_sit_ms: number | null }

export class SitToStandCounter {
  state: Phase = 'idle'
  stands = 0
  shallow = 0
  readonly transitions: Transition[] = []
  readonly repDurations: number[] = []
  private candidate: Phase | null = null
  private candidateSince = 0
  private riseStart: number | null = null
  private standAt: number | null = null
  private sitStart: number | null = null
  private peak = 0
  firstRiseMs: number | null = null
  readonly standTimes: number[] = []

  constructor(readonly sessionId: string, readonly thresholds: SitToStandThresholds = FIVE_XSTS_THRESHOLDS) {
    if (!(thresholds.seated_drop > 0 && thresholds.seated_drop < thresholds.standing_drop)) {
      throw new Error('Require 0 < seated_drop < standing_drop')
    }
  }

  private wanted(drop: number): Phase | null {
    const th = this.thresholds
    const seatedNow = drop < th.seated_drop
    const standingNow = drop > th.standing_drop
    switch (this.state) {
      case 'idle': return standingNow ? 'standing' : seatedNow ? 'seated' : null
      case 'seated': return drop > th.seated_drop + th.hysteresis ? 'rising' : null
      case 'rising': return standingNow ? 'standing' : seatedNow ? 'seated' : null
      case 'standing': return drop < th.standing_drop - th.hysteresis ? 'sitting' : null
      case 'sitting': return seatedNow ? 'seated' : standingNow ? 'standing' : null
    }
  }

  /** One frame. `drop` is `null` when the joints were not seen; nothing changes then. */
  push(drop: number | null, tMs: number): CounterEvent[] {
    if (drop === null) return []
    if (this.state === 'rising') this.peak = Math.max(this.peak, drop)
    const next = this.wanted(drop)
    if (next === null) { this.candidate = null; return [] }
    if (this.candidate !== next) { this.candidate = next; this.candidateSince = tMs }
    // The first frame of a new state starts its clock; it must hold for min_phase_ms.
    if (tMs - this.candidateSince < this.thresholds.min_phase_ms && this.state !== 'idle') return []
    const at = this.state === 'idle' ? tMs : this.candidateSince
    return this.enter(next, at, drop)
  }

  private enter(next: Phase, tMs: number, drop: number): CounterEvent[] {
    const previous = this.state
    this.state = next
    this.candidate = null
    const events: CounterEvent[] = [{
      type: 'phase', session_id: this.sessionId, exercise: 'chair_stand', phase: next,
      t_ms: Math.round(tMs), rep: this.stands, source: 'browser-rules', version: 1,
    }]
    if (next === 'rising') { this.riseStart = tMs; this.peak = drop }
    if (next === 'standing' && previous === 'rising') {
      this.stands += 1
      const riseStart = this.riseStart ?? tMs
      this.firstRiseMs ??= riseStart
      this.standTimes.push(tMs)
      this.standAt = tMs
      this.transitions.push({ rep: this.stands, sit_to_stand_ms: Math.round(tMs - riseStart), stand_to_sit_ms: null })
      events.push({
        type: 'stand', session_id: this.sessionId, exercise: 'chair_stand', rep: this.stands,
        t_ms: Math.round(tMs), rise_start_ms: Math.round(riseStart), rise_ms: Math.round(tMs - riseStart),
        flags: [], source: 'browser-rules', version: 1,
      })
    }
    if (next === 'seated' && previous === 'rising') {
      this.shallow += 1
      events.push({ type: 'shallow_attempt', rep: this.stands, t_ms: Math.round(tMs), cues: ['Stand all the way up'] })
    }
    if (next === 'sitting') this.sitStart = tMs
    if (next === 'seated' && previous === 'sitting' && this.standAt !== null && this.riseStart !== null) {
      const transition = this.transitions.at(-1)
      const sitMs = Math.round(tMs - (this.sitStart ?? tMs))
      if (transition) transition.stand_to_sit_ms = sitMs
      const duration = Math.round(tMs - this.riseStart)
      this.repDurations.push(duration)
      events.push({
        type: 'rep_event', session_id: this.sessionId, exercise: 'chair_stand', rep: this.stands,
        phase: 'seated', duration_ms: duration, rise_ms: Math.round(this.standAt - this.riseStart), sit_ms: sitMs,
        rise_start_ms: Math.round(this.riseStart), stand_ms: Math.round(this.standAt),
        sit_start_ms: Math.round(this.sitStart ?? tMs), seated_ms: Math.round(tMs),
        depth_score: Math.min(this.peak / this.thresholds.standing_drop, 1),
        quality: { status: 'pass' }, flags: [], cues: [], source: 'browser-rules', version: 1,
      })
      this.standAt = null
    }
    return events
  }

  /** Time from the first rise to the given stand (5xSTS: the fifth), in seconds. */
  totalSeconds(stand = this.stands): number | null {
    const at = this.standTimes[stand - 1]
    if (this.firstRiseMs === null || at === undefined) return null
    return Math.round((at - this.firstRiseMs) / 10) / 100
  }
}
