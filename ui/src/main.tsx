import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import RecognitionDashboard from './dashboard/RecognitionDashboard'
import TrackerApp from './tracker/TrackerApp'
import OpsApp from './ops/OpsApp'
import { REPLAY } from './replay'
import { installServerless } from './browser/serverless'
import './style.css'

// Three screens, one bundle: `/tracker` is the Home and Clinic views of the movement tracker;
// `/ops` is the data and logs pages; everything else is the recognition dashboard.
const tracker = REPLAY || location.pathname.startsWith('/tracker')

// The static build has no paths: the data pages are `index.html?view=ops`, and `/api/...`
// calls go to the analysis engine running in this browser.
const ops = REPLAY ? new URLSearchParams(location.search).get('view') === 'ops' : location.pathname.startsWith('/ops')
if (REPLAY) installServerless()

createRoot(document.getElementById('app')!).render(
  <StrictMode>{ops ? <OpsApp /> : tracker ? <TrackerApp /> : <RecognitionDashboard />}</StrictMode>,
)
