// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import '@testing-library/jest-dom/vitest'
import { afterEach, expect, test, vi } from 'vitest'
import CameraSelect from './CameraSelect'

afterEach(cleanup)

test('the picker names the cameras and sends the index', async () => {
  const onChange = vi.fn()
  const load = () => Promise.resolve([
    { index: 0, name: 'QC Front Camera', label: 'Front camera (built-in)' },
    { index: 1, name: 'USB Cam', label: 'USB Cam' },
  ])
  render(<CameraSelect value={0} onChange={onChange} load={load} />)
  expect(await screen.findByRole('option', { name: 'Front camera (built-in)' })).toBeInTheDocument()
  fireEvent.change(screen.getByRole('combobox'), { target: { value: '1' } })
  expect(onChange).toHaveBeenCalledWith(1)
})

test('without the list it still offers the current index', () => {
  render(<CameraSelect value={5} onChange={() => undefined} load={() => Promise.reject(new Error('offline'))} />)
  expect(screen.getByRole('option', { name: 'Camera 5' })).toBeInTheDocument()
  expect(screen.getByRole('option', { name: 'Camera 0' })).toBeInTheDocument()
})

test('starts on the saved camera by name, else the preferred one, else the first', async () => {
  const { pickCamera } = await import('./CameraSelect')
  const list = [
    { index: 0, name: 'Orbbec Femto Bolt RGB Camera', label: 'Orbbec Femto Bolt RGB Camera' },
    { index: 1, name: 'QC Front Camera', label: 'Front camera (built-in)', preferred: true },
  ]
  expect(pickCamera(list, null)).toBe(1)
  expect(pickCamera(list, 'Orbbec Femto Bolt RGB Camera')).toBe(0)
  expect(pickCamera(list, 'Unplugged webcam')).toBe(1)
  expect(pickCamera([{ index: 3, name: 'USB', label: 'USB' }], null)).toBe(3)
  expect(pickCamera([], null)).toBeNull()
})
