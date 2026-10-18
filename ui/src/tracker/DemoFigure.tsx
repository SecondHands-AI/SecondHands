import { useEffect, useRef, useState } from 'react'

/**
 * A small looping stick figure that shows the movement for each protocol on the Home
 * view, so a person testing alone can see what to do as well as read it. Drawn as SVG
 * from keyframes; no images, no model, nothing sent anywhere. Balance figures follow
 * the side in the counter's phase (`ready_left`, `holding_right`, ...).
 */

type P = [number, number]
interface Pose {
  neck: P; hip: P
  /** Near (or the person's right) leg and far (or left) leg: knee, ankle. */
  legs: [[P, P], [P, P]]
  /** Elbow and hand per arm; or crossed over the chest, as the chair-stand protocol asks;
   * or hanging at the sides, placed from the trunk. */
  arms: [[P, P], [P, P]] | 'crossed' | 'hang'
}
export interface Frame { ms: number; pose: Pose; x?: number; facing?: 1 | -1 }
interface Figure {
  view: 'side' | 'front'; frames: Frame[]; label: string; props?: Prop[]
  /** A second, front-facing panel in step with the first (sit-to-stand: the folded arms read best from the front). */
  companion?: Frame[]
}
type Prop = 'chair' | 'cone' | 'lines' | 'marker'

const GROUND = 183
const HANG = 'hang' as const

// ---- Side view (facing right; feet at x = 0) ----
const STAND: Pose = { neck: [0, 53], hip: [0, 103], legs: [[[0, 143], [0, GROUND]], [[-2, 143], [-2, GROUND]]], arms: 'crossed' }
const SEATED: Pose = { neck: [-32, 93], hip: [-36, 143], legs: [[[2, 143], [0, GROUND]], [[0, 144], [-2, GROUND]]], arms: 'crossed' }
const RISING: Pose = { neck: [6, 93], hip: [-20, 135], legs: [[[4, 145], [0, GROUND]], [[2, 146], [-2, GROUND]]], arms: 'crossed' }
const withArms = (pose: Pose, arms: Pose['arms']): Pose => ({ ...pose, arms })

const W1: Pose = { neck: [2, 54], hip: [0, 104], legs: [[[8, 143], [16, 182]], [[-4, 143], [-14, 180]]], arms: [[[-6, 79], [-10, 100]], [[6, 79], [12, 100]]] }
const W2: Pose = { neck: [2, 52], hip: [0, 102], legs: [[[2, 143], [0, GROUND]], [[8, 135], [2, 170]]], arms: [[[3, 79], [5, 102]], [[3, 79], [5, 102]]] }
const W1_ARMS = W1.arms as [[P, P], [P, P]]
const W3: Pose = { ...W1, legs: [W1.legs[1], W1.legs[0]], arms: [W1_ARMS[1], W1_ARMS[0]] }
const W4: Pose = { ...W2, legs: [W2.legs[1], W2.legs[0]] }
const WALK = [W1, W2, W3, W4]

function walk(from: number, to: number, facing: 1 | -1, ms: number): Frame[] {
  const steps = 8
  return Array.from({ length: steps }, (_, i) => ({ ms: ms / steps, pose: WALK[i % 4]!, x: from + (to - from) * (i + 1) / steps, facing }))
}

// ---- Front view (facing the camera; centre at x = 0; the person's right is on the viewer's left) ----
const FRONT_ARMS: [[P, P], [P, P]] = [[[-18, 80], [-19, 103]], [[18, 80], [19, 103]]]
const FRONT: Pose = { neck: [0, 53], hip: [0, 103], legs: [[[-9, 143], [-9, GROUND]], [[9, 143], [9, GROUND]]], arms: FRONT_ARMS }
const TOGETHER: Pose = { ...FRONT, legs: [[[-4, 143], [-4, GROUND]], [[4, 143], [4, GROUND]]] }
const sway = (dx: number): Pose => ({ ...TOGETHER, neck: [dx, 53], hip: [dx / 3, 103] })
const KNEE_UP: [P, P] = [[-10, 121], [-8, 153]]
const mirror = ([a, b]: [P, P]): [P, P] => [[-a[0], a[1]], [-b[0], b[1]]]
const kneeUp = (side: 'right' | 'left'): Pose => side === 'right'
  ? { ...FRONT, legs: [KNEE_UP, FRONT.legs[1]] } : { ...FRONT, legs: [FRONT.legs[0], mirror(KNEE_UP)] }
const SIDE_LEG: [P, P] = [[-22, 141], [-34, 176]]
const sideLeg = (side: 'right' | 'left'): Pose => side === 'right'
  ? { ...TOGETHER, legs: [SIDE_LEG, TOGETHER.legs[1]], arms: [[[-22, 76], [-30, 96]], FRONT_ARMS[1]] }
  : { ...TOGETHER, legs: [TOGETHER.legs[0], mirror(SIDE_LEG)], arms: [FRONT_ARMS[0], [[22, 76], [30, 96]]] }

function balanceFrames(make: (side: 'right' | 'left') => Pose, rest: Pose, sides: ('right' | 'left')[]): Frame[] {
  return sides.flatMap(side => [
    { ms: 700, pose: rest }, { ms: 500, pose: make(side) }, { ms: 1600, pose: make(side) }, { ms: 500, pose: rest },
  ])
}

// Front view of the chair stand: seated, the thighs point at the camera, so the hips sit low.
const SEATED_F: Pose = { neck: [0, 95], hip: [0, 143], legs: [[[-11, 146], [-11, GROUND]], [[11, 146], [11, GROUND]]], arms: 'crossed' }
const RISING_F: Pose = { neck: [0, 84], hip: [0, 130], legs: [[[-10, 152], [-10, GROUND]], [[10, 152], [10, GROUND]]], arms: 'crossed' }
const STAND_F: Pose = { ...FRONT, legs: [[[-8, 143], [-8, GROUND]], [[8, 143], [8, GROUND]]], arms: 'crossed' }

const SIT_TO_STAND: Figure = {
  view: 'side', props: ['chair'], label: 'Demonstration: arms crossed, stand all the way up, then sit all the way down.',
  frames: [
    { ms: 600, pose: SEATED }, { ms: 450, pose: RISING }, { ms: 450, pose: STAND }, { ms: 400, pose: STAND },
    { ms: 500, pose: RISING }, { ms: 450, pose: SEATED },
  ],
  companion: [
    { ms: 600, pose: SEATED_F }, { ms: 450, pose: RISING_F }, { ms: 450, pose: STAND_F }, { ms: 400, pose: STAND_F },
    { ms: 500, pose: RISING_F }, { ms: 450, pose: SEATED_F },
  ],
}

// ---- Gestures: one hand up to start, both hands up to stop (front view) ----
export type GestureKind = 'start' | 'stop'

function gesturePose(seated: boolean, right: 'down' | 'up', left: 'down' | 'up'): Pose {
  const base = seated ? SEATED_F : STAND_F
  const [x, y] = base.neck
  const down = (side: -1 | 1): [P, P] => [[x + side * 17, y + 27], [x + side * 18, y + 50]]
  const up = (side: -1 | 1): [P, P] => [[x + side * 24, y - 10], [x + side * 22, y - 34]]
  return { ...base, arms: [right === 'up' ? up(-1) : down(-1), left === 'up' ? up(1) : down(1)] }
}

export function gestureFigure(kind: GestureKind, seated: boolean): Figure {
  const rest = gesturePose(seated, 'down', 'down')
  const raised = kind === 'start' ? gesturePose(seated, 'up', 'down') : gesturePose(seated, 'up', 'up')
  return {
    view: 'front', props: seated ? ['chair'] : [],
    label: kind === 'start'
      ? 'Demonstration: raise one hand above your head and hold it for a moment to start.'
      : 'Demonstration: raise both hands above your head and hold them to stop.',
    frames: [{ ms: 700, pose: rest }, { ms: 400, pose: raised }, { ms: kind === 'start' ? 1200 : 1600, pose: raised }, { ms: 400, pose: rest }],
  }
}

export function figureFor(protocol: string, phase = ''): Figure {
  const side = phase.endsWith('_left') ? 'left' : phase.endsWith('_right') ? 'right' : null
  const sides: ('right' | 'left')[] = side ? [side] : ['right', 'left']
  switch (protocol) {
    case '5xsts':
    case 'cs-30':
      return SIT_TO_STAND
    case 'step-2min':
      return {
        view: 'front', props: ['marker'], label: 'Demonstration: march in place, lifting each knee to the marker.',
        frames: [{ ms: 350, pose: FRONT }, { ms: 350, pose: kneeUp('right') }, { ms: 350, pose: FRONT }, { ms: 350, pose: kneeUp('left') }],
      }
    case 'balance-sbs':
      return {
        view: 'front', label: 'Demonstration: feet together, side by side, and stand still.',
        frames: [{ ms: 900, pose: sway(-1.5) }, { ms: 900, pose: sway(1.5) }],
      }
    case 'balance-knee-lift':
      return {
        view: 'front', label: `Demonstration: lift your ${side ?? 'right, then left,'} knee and hold.`,
        frames: balanceFrames(kneeUp, FRONT, sides),
      }
    case 'balance-side-leg':
      return {
        view: 'front', label: `Demonstration: lift your ${side ?? 'right, then left,'} leg out to the side and hold.`,
        frames: balanceFrames(sideLeg, TOGETHER, sides),
      }
    case 'gait-4m':
      return {
        view: 'side', props: ['lines'], label: 'Demonstration: walk at your normal pace from the start line past the finish line.',
        frames: [{ ms: 500, pose: withArms(STAND, HANG), x: 18, facing: 1 }, ...walk(18, 182, 1, 3200), { ms: 300, pose: withArms(STAND, HANG), x: 182, facing: 1 }],
      }
    case 'tug':
      return {
        view: 'side', props: ['chair', 'cone'], label: 'Demonstration: stand up, walk to the marker, turn, walk back and sit down.',
        frames: [
          { ms: 700, pose: withArms(SEATED, HANG), x: 70, facing: 1 },
          { ms: 450, pose: withArms(RISING, HANG), x: 70, facing: 1 },
          { ms: 350, pose: withArms(STAND, HANG), x: 70, facing: 1 },
          ...walk(70, 150, 1, 1800),
          { ms: 350, pose: withArms(STAND, HANG), x: 150, facing: -1 },
          ...walk(150, 70, -1, 1800),
          { ms: 350, pose: withArms(STAND, HANG), x: 70, facing: 1 },
          { ms: 450, pose: withArms(RISING, HANG), x: 70, facing: 1 },
          { ms: 450, pose: withArms(SEATED, HANG), x: 70, facing: 1 },
        ],
      }
    default:
      return SIT_TO_STAND
  }
}

// ---- Interpolation ----
const lerp = (a: number, b: number, t: number) => a + (b - a) * t
const lerpP = (a: P, b: P, t: number): P => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)]

function crossedArms(neck: P, hip: P): [[P, P], [P, P]] {
  const len = Math.hypot(neck[0] - hip[0], neck[1] - hip[1]) || 1
  const up: P = [(neck[0] - hip[0]) / len, (neck[1] - hip[1]) / len]
  const forward: P = [-up[1], up[0]]
  const along = (f: number, out: number): P => [lerp(neck[0], hip[0], f) + forward[0] * out, lerp(neck[1], hip[1], f) + forward[1] * out]
  const arm: [P, P] = [along(0.45, 17), along(0.18, 14)]
  return [arm, arm]
}

function hangingArms(neck: P, hip: P): [[P, P], [P, P]] {
  const len = Math.hypot(neck[0] - hip[0], neck[1] - hip[1]) || 1
  const down: P = [(hip[0] - neck[0]) / len, (hip[1] - neck[1]) / len]
  const forward: P = [down[1], -down[0]]
  const at = (d: number, out: number): P => [neck[0] + down[0] * d + forward[0] * out, neck[1] + 5 + down[1] * d + forward[1] * out]
  const arm: [P, P] = [at(24, 3), at(45, 7)]
  return [arm, arm]
}

/** Front view: each hand on the opposite shoulder, the forearms an X across the chest. */
function crossedArmsFront(neck: P): [[P, P], [P, P]] {
  const [x, y] = neck
  return [[[x - 15, y + 30], [x + 11, y + 9]], [[x + 15, y + 30], [x - 11, y + 9]]]
}

function armsOf(pose: Pose, front = false): [[P, P], [P, P]] {
  if (pose.arms === 'crossed') return front ? crossedArmsFront(pose.neck) : crossedArms(pose.neck, pose.hip)
  if (pose.arms === 'hang') return hangingArms(pose.neck, pose.hip)
  return pose.arms
}

export interface Sample { pose: Omit<Pose, 'arms'> & { arms: [[P, P], [P, P]] }; x: number; facing: 1 | -1 }

/** The figure at time `t` in its loop; segments ease in and out. */
export function sampleAt(frames: Frame[], t: number, baseX: number, front = false): Sample {
  const total = frames.reduce((sum, f) => sum + f.ms, 0)
  let time = ((t % total) + total) % total
  let index = 0
  while (index < frames.length - 1 && time >= frames[index]!.ms) { time -= frames[index]!.ms; index++ }
  const to = frames[index]!
  const from = frames[(index - 1 + frames.length) % frames.length]!
  const raw = to.ms ? Math.min(time / to.ms, 1) : 1
  const e = raw * raw * (3 - 2 * raw)
  const fromArms = armsOf(from.pose, front), toArms = armsOf(to.pose, front)
  const fromX = from.x ?? baseX, toX = to.x ?? baseX
  // A loop that jumps back to the start (the walk) does not glide across the floor.
  const x = Math.abs(toX - fromX) > 60 ? toX : lerp(fromX, toX, e)
  return {
    pose: {
      neck: lerpP(from.pose.neck, to.pose.neck, e),
      hip: lerpP(from.pose.hip, to.pose.hip, e),
      legs: [0, 1].map(i => [lerpP(from.pose.legs[i]![0], to.pose.legs[i]![0], e), lerpP(from.pose.legs[i]![1], to.pose.legs[i]![1], e)]) as [[P, P], [P, P]],
      arms: [0, 1].map(i => [lerpP(fromArms[i]![0], toArms[i]![0], e), lerpP(fromArms[i]![1], toArms[i]![1], e)]) as [[P, P], [P, P]],
    },
    x,
    facing: raw < 0.5 ? (from.facing ?? 1) : (to.facing ?? 1),
  }
}

function reducedMotion(): boolean {
  try { return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false } catch { return false }
}

function useLoopTime(): number {
  const [t, setT] = useState(0)
  const start = useRef<number | null>(null)
  useEffect(() => {
    if (reducedMotion() || typeof requestAnimationFrame === 'undefined') return
    let id = 0
    const tick = (now: number) => {
      start.current ??= now
      setT(now - start.current)
      id = requestAnimationFrame(tick)
    }
    id = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(id)
  }, [])
  return t
}

const path = (...points: P[]) => points.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(' ')

interface PanelProps { view: 'side' | 'front'; frames: Frame[]; props: Prop[]; t: number; chairX: number; caption?: string }

/** One 200 x 200 panel: the props, then the figure at time `t`. */
function Panel({ view, frames, props, t, chairX, caption }: PanelProps) {
  const front = view === 'front'
  const baseX = front ? 100 : 112
  const { pose, x, facing } = sampleAt(frames, t, baseX, front)
  const hipJoint = (i: number): P => front ? [pose.hip[0] + (i ? 8 : -8), pose.hip[1]] : pose.hip
  const shoulder = (i: number): P => front ? [pose.neck[0] + (i ? 14 : -14), pose.neck[1] + 5] : [pose.neck[0], pose.neck[1] + 5]
  const up: P = [pose.neck[0] - pose.hip[0], pose.neck[1] - pose.hip[1]]
  const len = Math.hypot(up[0], up[1]) || 1
  const head: P = [pose.neck[0] + up[0] / len * 15, pose.neck[1] + up[1] / len * 15]
  const toe = (ankle: P, i: number): P => front ? [ankle[0] + (i ? 6 : -6), ankle[1]] : [ankle[0] + 10, ankle[1]]
  const leg = (i: number) => <path d={path(hipJoint(i), pose.legs[i]![0], pose.legs[i]![1], toe(pose.legs[i]![1], i))} />
  const arm = (i: number) => <path d={path(shoulder(i), pose.arms[i]![0], pose.arms[i]![1])} />
  const chair = props.includes('chair')
  return <g>
    <line className="demo-ground" x1="8" x2="192" y1={GROUND + 1} y2={GROUND + 1} />
    {chair && !front && <g className="demo-prop" transform={`translate(${chairX} 0)`}>
      <path d={path([-54, 147], [-10, 147])} /><path d={path([-50, 147], [-50, GROUND])} /><path d={path([-14, 147], [-14, GROUND])} />
      <path d={path([-52, 147], [-52, 92])} />
    </g>}
    {chair && front && <g className="demo-prop">
      <path d={path([76, 92], [76, GROUND])} /><path d={path([124, 92], [124, GROUND])} /><path d={path([76, 104], [124, 104])} />
      <path d={path([72, 150], [128, 150])} />
    </g>}
    {props.includes('cone') && <path className="demo-prop" d={path([166, GROUND], [172, 160], [178, GROUND])} />}
    {props.includes('lines') && <g className="demo-prop"><path d={path([40, 150], [40, GROUND])} /><path d={path([160, 150], [160, GROUND])} /></g>}
    {props.includes('marker') && <path className="demo-prop dashed" d={path([60, 121], [140, 121])} />}
    {front
      ? <g className="demo-body" transform={`translate(${baseX} 0)`}>
        {leg(0)}{leg(1)}
        <path d={path(hipJoint(0), hipJoint(1))} />
        <path d={path(pose.hip, pose.neck)} />
        <path d={path(shoulder(0), shoulder(1))} />
        <circle cx={head[0]} cy={head[1]} r="10" />
        {arm(0)}{arm(1)}
      </g>
      // Side view: the far limbs (index 1) first and lighter, the near limbs over the body.
      : <g className="demo-body" transform={`translate(${x} 0) scale(${facing} 1)`}>
        <g opacity={0.4}>{leg(1)}{arm(1)}</g>
        <path d={path(pose.hip, pose.neck)} />
        <circle cx={head[0]} cy={head[1]} r="10" />
        {leg(0)}{arm(0)}
      </g>}
    {caption && <text className="demo-caption" x="100" y="198" textAnchor="middle">{caption}</text>}
  </g>
}

/** `at` fixes the time in the loop (for stills); otherwise the figure animates. */
interface DemoProps { protocol: string; phase?: string; at?: number; gesture?: { kind: GestureKind; seated: boolean }; className?: string }

export default function DemoFigure({ protocol, phase, at, gesture, className = '' }: DemoProps) {
  const figure = gesture ? gestureFigure(gesture.kind, gesture.seated) : figureFor(protocol, phase)
  const t = useLoopTime()
  const total = figure.frames.reduce((sum, f) => sum + f.ms, 0)
  // With reduced motion, hold the most telling moment: standing, or the lift held.
  const time = at ?? (reducedMotion() ? total * 0.55 : t)
  const props = figure.props ?? []
  const chairX = protocol === 'tug' ? 70 : 112
  if (figure.companion) {
    return <svg className={`demo-figure pair ${className}`.trim()} viewBox="0 0 400 212" role="img" aria-label={figure.label}>
      <Panel view={figure.view} frames={figure.frames} props={props} t={time} chairX={chairX} caption="Side" />
      <g transform="translate(200 0)"><Panel view="front" frames={figure.companion} props={props} t={time} chairX={chairX} caption="Front" /></g>
    </svg>
  }
  return <svg className={`demo-figure ${className}`.trim()} viewBox="0 0 200 200" role="img" aria-label={figure.label}>
    <Panel view={figure.view} frames={figure.frames} props={props} t={time} chairX={chairX} />
  </svg>
}
