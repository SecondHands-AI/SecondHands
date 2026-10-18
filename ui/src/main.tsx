import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import RecognitionDashboard from './dashboard/RecognitionDashboard'
import TrackerApp from './tracker/TrackerApp'
import OpsApp from './ops/OpsApp'
import { REPLAY } from './replay'
import './style.css'

// Two screens, one bundle: `/tracker` is the Home and Clinic views of the movement tracker;
// everything else is the recognition dashboard.
const tracker = REPLAY || location.pathname.startsWith('/tracker')

const ops = !REPLAY && location.pathname.startsWith('/ops')

createRoot(document.getElementById('app')!).render(
  <StrictMode>{ops ? <OpsApp /> : tracker ? <TrackerApp /> : <RecognitionDashboard />}</StrictMode>,
)
