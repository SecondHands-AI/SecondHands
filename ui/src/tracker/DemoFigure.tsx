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
interface Figure { view: 'side' | 'front'; frames: Frame[]; label: string; props?: Prop[] }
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

const SIT_TO_STAND: Figure = {
  view: 'side', props: ['chair'], label: 'Demonstration: arms crossed, stand all the way up, then sit all the way down.',
  frames: [
    { ms: 600, pose: SEATED }, { ms: 450, pose: RISING }, { ms: 450, pose: STAND }, { ms: 400, pose: STAND },
    { ms: 500, pose: RISING }, { ms: 450, pose: SEATED },
  ],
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

function armsOf(pose: Pose): [[P, P], [P, P]] {
  if (pose.arms === 'crossed') return crossedArms(pose.neck, pose.hip)
  if (pose.arms === 'hang') return hangingArms(pose.neck, pose.hip)
  return pose.arms
}

export interface Sample { pose: Omit<Pose, 'arms'> & { arms: [[P, P], [P, P]] }; x: number; facing: 1 | -1 }

/** The figure at time `t` in its loop; segments ease in and out. */
export function sampleAt(frames: Frame[], t: number, baseX: number): Sample {
  const total = frames.reduce((sum, f) => sum + f.ms, 0)
  let time = ((t % total) + total) % total
  let index = 0
  while (index < frames.length - 1 && time >= frames[index]!.ms) { time -= frames[index]!.ms; index++ }
  const to = frames[index]!
  const from = frames[(index - 1 + frames.length) % frames.length]!
  const raw = to.ms ? Math.min(time / to.ms, 1) : 1
  const e = raw * raw * (3 - 2 * raw)
  const fromArms = armsOf(from.pose), toArms = armsOf(to.pose)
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

/** `at` fixes the time in the loop (for stills); otherwise the figure animates. */
export default function DemoFigure({ protocol, phase, at }: { protocol: string; phase?: string; at?: number }) {
  const figure = figureFor(protocol, phase)
  const t = useLoopTime()
  const baseX = figure.view === 'front' ? 100 : 112
  const total = figure.frames.reduce((sum, f) => sum + f.ms, 0)
  // With reduced motion, hold the most telling moment: standing, or the lift held.
  const { pose, x, facing } = sampleAt(figure.frames, at ?? (reducedMotion() ? total * 0.55 : t), baseX)
  const front = figure.view === 'front'
  const hipJoint = (i: number): P => front ? [pose.hip[0] + (i ? 8 : -8), pose.hip[1]] : pose.hip
  const shoulder = (i: number): P => front ? [pose.neck[0] + (i ? 14 : -14), pose.neck[1] + 5] : [pose.neck[0], pose.neck[1] + 5]
  const up: P = [pose.neck[0] - pose.hip[0], pose.neck[1] - pose.hip[1]]
  const len = Math.hypot(up[0], up[1]) || 1
  const head: P = [pose.neck[0] + up[0] / len * 15, pose.neck[1] + up[1] / len * 15]
  const toe = (ankle: P, i: number): P => front ? [ankle[0] + (i ? 6 : -6), ankle[1]] : [ankle[0] + 10, ankle[1]]
  // Side view: the far limbs (index 1) are drawn first and lighter.
  const order = front ? [0, 1] : [1, 0]
  const limb = (i: number) => <g key={i} opacity={!front && i === 1 ? 0.4 : 1}>
    <path d={path(hipJoint(i), pose.legs[i]![0], pose.legs[i]![1], toe(pose.legs[i]![1], i))} />
    <path d={path(shoulder(i), pose.arms[i]![0], pose.arms[i]![1])} />
  </g>
  const sideX = x
  return <svg className="demo-figure" viewBox="0 0 200 200" role="img" aria-label={figure.label}>
    <line className="demo-ground" x1="8" x2="192" y1={GROUND + 1} y2={GROUND + 1} />
    {figure.props?.includes('chair') && <g className="demo-prop" transform={`translate(${protocol === 'tug' ? 70 : baseX} 0)`}>
      <path d={path([-54, 147], [-10, 147])} /><path d={path([-50, 147], [-50, GROUND])} /><path d={path([-14, 147], [-14, GROUND])} />
      <path d={path([-52, 147], [-52, 92])} />
    </g>}
    {figure.props?.includes('cone') && <path className="demo-prop" d={path([166, GROUND], [172, 160], [178, GROUND])} />}
    {figure.props?.includes('lines') && <g className="demo-prop"><path d={path([40, 150], [40, GROUND])} /><path d={path([160, 150], [160, GROUND])} /></g>}
    {figure.props?.includes('marker') && <path className="demo-prop dashed" d={path([60, 121], [140, 121])} />}
    <g className="demo-body" transform={front ? `translate(${baseX} 0)` : `translate(${sideX} 0) scale(${facing} 1)`}>
      {limb(order[0]!)}
      <path d={path(pose.hip, pose.neck)} />
      {front && <path d={path(shoulder(0), shoulder(1))} />}
      {front && <path d={path(hipJoint(0), hipJoint(1))} />}
      <circle cx={head[0]} cy={head[1]} r="10" />
      {limb(order[1]!)}
    </g>
  </svg>
}
