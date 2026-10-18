const paths: Record<string, string> = {
  camera: 'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  arrow: 'M4 12h16 M14 6l6 6-6 6',
  check: 'M5 12l4 4L19 6',
  shield: 'M12 3l8 3v6c0 5-8 9-8 9S4 17 4 12V6z M8 12l3 3 5-6',
  chair: 'M6 3h12v9H6z M5 12h14v3H5z M6 15v6 M18 15v6',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 6v6l4 2',
  chart: 'M4 20V10 M10 20V4 M16 20v-7 M22 20V7',
  file: 'M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h6',
  home: 'M3 10l9-7 9 7 M5 9v12h5v-7h4v7h5V9',
  volume: 'M4 9h4l5-4v14l-5-4H4z M17 8c2 2 2 6 0 8 M20 5c4 4 4 10 0 14',
  download: 'M12 3v12 M7 10l5 5 5-5 M4 16v5h16v-5',
  person: 'M16 6a4 4 0 1 1-8 0 4 4 0 0 1 8 0 M4 22v-3a8 8 0 0 1 16 0v3',
  play: 'M8 4l12 8-12 8z',
  pause: 'M8 5v14 M16 5v14',
  stop: 'M6 6h12v12H6z',
  refresh: 'M20 11a8 8 0 1 0-2 6 M20 4v7h-7',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 11v6 M12 7v1',
  alert: 'M12 3L2 21h20z M12 9v5 M12 17v1',
  eye: 'M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7 M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  trash: 'M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15 M10 10v7 M14 10v7',
  close: 'M6 6l12 12 M6 18L18 6',
  settings: 'M4 7h16 M4 17h16 M8 4v6 M16 14v6',
  plus: 'M12 4v16 M4 12h16',
}
export default function Icon({ name, size = 20 }: { name: string; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name] || paths.info} /></svg>
}
export function Brand() {
  return <a className="sh-brand" href="#patient" aria-label="SecondHands home"><span className="sh-brand-mark" aria-hidden="true"><i /><i /><i /><i /></span><span>SecondHands</span></a>
}
