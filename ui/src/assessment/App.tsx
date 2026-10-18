import { lazy, Suspense, useEffect, useState } from 'react'
import { api } from './api'
import { useAssessment } from './useAssessment'
import Patient from './Patient'
import Review, { LiveReview } from './Review'
import History, { ProtocolView } from './History'
import Icon, { Brand } from './Icon'
import './assessment.css'

const RecognitionDashboard = lazy(() => import('../dashboard/RecognitionDashboard'))

export default function App() {
  const [route, setRoute] = useState(location.hash.slice(1) || 'patient')
  const [unsavedReview, setUnsavedReview] = useState(false)
  const [online, setOnline] = useState<boolean | null>(null)
  const [largeText, setLargeText] = useState(() => localStorage.getItem('secondhands-large-text') === 'true')
  const [contrast, setContrast] = useState(() => localStorage.getItem('secondhands-contrast') === 'true')
  const c = useAssessment()
  const clinic = route !== 'patient' && !route.startsWith('how-')
  const reviewId = route.startsWith('review/') ? route.slice(7) : null
  useEffect(() => {
    const change = () => {
      const next = location.hash.slice(1) || 'patient'
      if (next === route) return
      if (unsavedReview && !window.confirm('This review has unsaved changes. Leave without saving them?')) {
        history.replaceState(history.state, '', `#${route}`); return
      }
      setUnsavedReview(false); setRoute(next); window.scrollTo({ top: 0 }); window.speechSynthesis?.cancel()
    }
    window.addEventListener('hashchange', change); return () => window.removeEventListener('hashchange', change)
  }, [route, unsavedReview])
  useEffect(() => {
    let alive = true
    const check = () => api.health().then(() => { if (alive) setOnline(true) }).catch(() => { if (alive) setOnline(false) })
    void check(); const timer = setInterval(check, 15000)
    return () => { alive = false; clearInterval(timer) }
  }, [])
  useEffect(() => { try { localStorage.setItem('secondhands-large-text', String(largeText)); localStorage.setItem('secondhands-contrast', String(contrast)) } catch { /* Preferences still work for this tab. */ } }, [largeText, contrast])
  useEffect(() => {
    document.title = `${route.startsWith('review') ? 'Movement review' : route === 'history' ? 'Assessments' : route === 'protocol' ? 'Protocol' : 'My check-in'} · SecondHands`
  }, [route])
  const currentReview = route === 'review' && c.summary ? c.summary.session_id : reviewId

  if (route === 'dashboard' && !c.active) return <div className="sh-legacy"><a className="sh-legacy-back" href="#patient">← Back to SecondHands assessment</a><Suspense fallback={<p>Loading recognition lab…</p>}><RecognitionDashboard /></Suspense></div>
  return <div className={`sh-app ${clinic ? 'is-clinic' : 'is-patient'} ${largeText ? 'sh-large-text' : ''} ${contrast ? 'sh-high-contrast' : ''} ${c.active ? 'has-active-check' : ''}`}>
    <a className="sh-skip" href="#main" onClick={event => { event.preventDefault(); const main = document.getElementById('main'); if (main) { main.tabIndex = -1; main.focus(); main.scrollIntoView() } }}>Skip to main content</a>
    {clinic && <aside className="sh-sidebar"><Brand /><p className="sh-side-label">CLINIC WORKSPACE</p><nav aria-label="Clinic navigation"><a href="#history" aria-label="Assessments" aria-current={route === 'history' ? 'page' : undefined}><Icon name="chart" /><span>Assessments</span></a><a href="#review" aria-label={c.active ? 'Live review' : 'Latest review'} aria-current={route.startsWith('review') ? 'page' : undefined}><Icon name="eye" /><span>{c.active ? 'Live review' : 'Latest review'}</span>{c.active && <i className="sh-live-dot" />}</a><a href="#protocol" aria-label="Protocol" aria-current={route === 'protocol' ? 'page' : undefined}><Icon name="file" /><span>Protocol</span></a><a href="#patient" aria-label="Patient view"><Icon name="person" /><span>Patient view</span></a></nav><div className="sh-side-bottom"><span className="sh-flower" aria-hidden="true">✳</span><p>Small movements.<br />Meaningful insights.</p><span><Icon name="shield" size={14} />On your device</span><a href="#dashboard" onClick={event => { if (c.active) event.preventDefault() }} aria-disabled={c.active}>Recognition lab ↗</a></div></aside>}
    <div className="sh-workspace">
      <header className="sh-topbar">{clinic ? <span className="sh-clinic-title">SecondHands <span>/</span> Clinic</span> : <Brand />}{!clinic && <nav aria-label="Main navigation"><a href="#patient" aria-current="page">My check-in</a><button onClick={() => document.getElementById('how-it-works')?.scrollIntoView({ behavior: 'smooth' })}>How it works</button><a href={c.active ? '#review' : '#history'}>Clinician view<Icon name="arrow" size={15} /></a></nav>}<div className="sh-header-status"><span className={`sh-service-dot ${online === true ? 'online' : online === false ? 'offline' : ''}`} /><span>{online === null ? 'Connecting' : online ? 'Local service ready' : 'Service offline'}</span>{clinic && <span className="sh-clinician-avatar"><Icon name="person" size={16} /></span>}</div></header>
      {!clinic && <div className="sh-accessibility"><span>Patient view</span><div><button aria-pressed={largeText} onClick={() => setLargeText(value => !value)}>Aa <span>Larger text</span></button><button aria-pressed={contrast} onClick={() => setContrast(value => !value)}><Icon name="eye" size={15} /><span>High contrast</span></button></div></div>}
      {online === false && <div className="sh-service-notice"><Icon name="info" /><span>The local service is offline. Start the app’s Python service to run a check or open saved assessments.</span></div>}
      {!clinic ? <Patient controller={c} /> : currentReview ? <Review key={currentReview} id={currentReview} onDirty={setUnsavedReview} onDeleted={() => { setUnsavedReview(false); if (c.summary?.session_id === currentReview) c.reset(); location.hash = 'history' }} /> : route === 'review' && c.active ? <LiveReview controller={c} /> : route === 'protocol' ? <ProtocolView /> : route === 'dashboard' ? <main id="main" className="sh-clinic-page"><h1>A check is active.</h1><p>Finish or stop it before opening the recognition lab, which uses the same camera.</p><a className="sh-button secondary" href="#patient">Back to the check</a></main> : <History refreshKey={c.summary?.session_id || ''} />}
      <footer className="sh-footer"><span>SecondHands <i>·</i> Thoughtful movement assessment</span><span><Icon name="shield" size={14} />Captured here. Reviewed here.</span></footer>
    </div>
    {c.active && <div className="sh-control-bar" role="region" aria-label="Active assessment controls"><div><Icon name="person" size={27} /><span><strong>You are in control.</strong><small>{c.state === 'running' ? 'Taking a break ends this timed attempt.' : 'Stop whenever you need to.'}</small></span></div><span className="sh-control-source"><i />{c.options?.source === 'replay' ? 'Synthetic example' : 'Camera on this device'}</span><div className="sh-control-buttons"><button className="sh-button secondary" disabled={c.state === 'finishing'} onClick={() => c.stop('pause')}><Icon name="pause" />Take a break</button><button className="sh-button danger" disabled={c.state === 'finishing'} onClick={() => c.stop()}><Icon name="stop" />{c.state === 'finishing' ? 'Saving…' : 'Stop check'}</button></div></div>}
  </div>
}
