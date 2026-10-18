// @vitest-environment happy-dom
import { cleanup, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test } from 'vitest'
import DemoFigure, { figureFor, sampleAt } from './DemoFigure'

afterEach(cleanup)

const PROTOCOLS = ['5xsts', 'cs-30', 'step-2min', 'balance-sbs', 'balance-knee-lift', 'balance-side-leg', 'gait-4m', 'tug']

test('every protocol has its own demonstration figure', () => {
  for (const protocol of PROTOCOLS) {
    render(<DemoFigure protocol={protocol} />)
    expect(screen.getByRole('img', { name: figureFor(protocol).label })).toBeInTheDocument()
    cleanup()
  }
  expect(new Set(PROTOCOLS.map(p => figureFor(p).label)).size).toBe(PROTOCOLS.length - 1)  // 5xsts and cs-30 share one
})

test('balance figures follow the side in the phase', () => {
  expect(figureFor('balance-knee-lift', 'holding_left').label).toMatch(/left knee/)
  expect(figureFor('balance-side-leg', 'ready_right').label).toMatch(/right leg/)
  expect(figureFor('balance-knee-lift', 'ready').label).toMatch(/right, then left/)
})

test('sampling eases between keyframes and loops', () => {
  const { frames } = figureFor('5xsts')
  const seated = sampleAt(frames, 0, 100).pose.hip
  const total = frames.reduce((sum, f) => sum + f.ms, 0)
  expect(sampleAt(frames, total, 100).pose.hip).toEqual(seated)
  const standing = sampleAt(frames, frames[0]!.ms + frames[1]!.ms + frames[2]!.ms, 100).pose.hip
  expect(standing[1]).toBeLessThan(seated[1])  // the hips rise when standing
})

test('gesture figures show one hand to start and both hands to stop', () => {
  render(<DemoFigure protocol="5xsts" gesture={{ kind: 'start', seated: true }} />)
  expect(screen.getByRole('img', { name: /raise one hand/ })).toBeInTheDocument()
  cleanup()
  render(<DemoFigure protocol="balance-sbs" gesture={{ kind: 'stop', seated: false }} />)
  expect(screen.getByRole('img', { name: /raise both hands/ })).toBeInTheDocument()
})
