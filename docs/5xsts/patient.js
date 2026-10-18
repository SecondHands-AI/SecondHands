/* SecondHands five-times sit-to-stand — patient view prototype.
 * Example mode (default) never touches the camera. Camera mode is preview-only until the
 * person ticks consent and presses Save or Start. No pose model, no automatic counting,
 * no scoring. Everything stays in this browser; persistence only via SHStore (IndexedDB).
 */
(function () {
  'use strict';

  const $ = (id) => document.getElementById(id);
  const el = {};
  ['subheading', 'steps', 'viewport', 'viewportLabel', 'modeChip', 'demoArt', 'cameraVideo', 'viewportOff', 'viewportOffText',
    'viewportCaption', 'snapshotCanvas', 'cameraStrip', 'consent', 'cameraOff', 'cameraStripText', 'stateLine', 'stepKicker',
    'stepTitle', 'stepText', 'stepNote', 'errorBox', 'breakNote', 'readAloud', 'readAloudLabel', 'actIntro', 'actSitting',
    'actStanding', 'actReady', 'actAttempt', 'actCameraOff', 'actFinished', 'modeExample', 'modeCamera', 'modeExplain',
    'startBtn', 'saveSeated', 'saveStanding', 'retakeSeated', 'retakeRefs', 'startAttempt', 'finishAttempt', 'standProgress',
    'standLabel', 'standDots', 'attemptNote', 'cameraOn', 'resultLine', 'savedState', 'saveLocal', 'openClinician',
    'retentionNote', 'demoClinicianLink', 'restart', 'deleteLocal', 'stopBtn', 'breakBtn', 'confirmDialog', 'confirmTitle',
    'confirmText', 'confirmOk', 'confirmCancel', 'largeText', 'live', 'refSeated', 'refStanding',
    'consentHintSeated', 'consentHintStanding', 'consentHintAttempt'].forEach((id) => { el[id] = $(id); });

  const PROTOCOL_ID = 'DRAFT-CUE-TO-FIFTH-STAND';
  const DEMO_TOTAL_MS = 14200;          // simulated attempt length
  const DEMO_STANDS_MS = [1500, 4500, 7600, 10500, 14200];
  const DEMO_SEATED_MS = [2800, 5800, 9000, 11800];
  const MIME_CANDIDATES = ['video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm', 'video/mp4;codecs=avc1', 'video/mp4'];

  const state = {
    step: 'intro',            // intro | sitting | standing | ready | attempt | finished
    mode: 'example',          // example | camera
    stream: null,
    recorder: null,
    chunks: [],
    refs: {
      seated: { saved: false, blob: null, url: null },
      standing: { saved: false, blob: null, url: null }
    },
    video: null,              // Blob after a real attempt
    attemptStart: null,       // performance.now() at Start
    result: null,             // { status, elapsedSeconds, reason, example }
    saved: false,             // persisted via SHStore in this session
    timers: [],
    stands: 0,
    demoStanding: false,
    attemptEnding: false
  };

  // ------------------------------------------------------------------ copy
  const COPY = {
    intro: {
      step: 1,
      sub: 'First, choose how you’d like to do this check.',
      kicker: 'Before we start',
      title: 'Choose how you’d like to do this check.',
      text: 'Example mode shows the whole check with an illustrated person. Your own camera is used only if you choose it.'
    },
    sitting: {
      step: 2,
      sub: 'First, let’s save your sitting and standing positions.',
      kicker: '01 / Sitting position',
      title: 'Sit comfortably. Cross your arms.',
      text: 'Keep your feet flat and your whole body in view.'
    },
    standing: {
      step: 2,
      sub: 'First, let’s save your sitting and standing positions.',
      kicker: '02 / Standing position',
      title: 'Stand up tall. Keep your arms crossed.',
      text: 'Stay in view of the camera. Take your time.'
    },
    ready: {
      step: 3,
      sub: 'Now the movement check.',
      kicker: '03 / Get set',
      title: 'Sit back down and get comfortable.',
      text: 'When you’re ready, press Start. Then stand up and sit down five times with your arms crossed.'
    },
    attempt: {
      step: 3,
      sub: 'Now the movement check.',
      kicker: '03 / Movement check',
      title: 'Stand up and sit down, five times.',
      text: 'Keep your arms crossed. Stop whenever you need to.'
    },
    cameraOff: {
      kicker: 'Camera is off',
      title: 'Your camera is turned off.',
      text: 'Turn it back on when you’re ready to continue, or press Stop to go back to the start.'
    }
  };

  // --------------------------------------------------------------- helpers
  function announce(text) {
    el.live.textContent = '';
    window.setTimeout(() => { el.live.textContent = text; }, 30);
  }
  function showError(text) {
    el.errorBox.textContent = text;
    el.errorBox.hidden = !text;
  }
  function clearTimers() {
    state.timers.forEach((t) => window.clearTimeout(t));
    state.timers = [];
  }
  function later(fn, ms) { state.timers.push(window.setTimeout(fn, ms)); }

  let cameraRequest = 0;
  function stopTracks() {
    cameraRequest += 1; // Invalidate a permission request that has not resolved yet.
    if (state.stream) {
      state.stream.getTracks().forEach((t) => { try { t.stop(); } catch (e) { /* already stopped */ } });
    }
    state.stream = null;
    if (el.cameraVideo.srcObject) {
      el.cameraVideo.pause();
      el.cameraVideo.srcObject = null;
    }
  }

  function revokeRef(pose) {
    const ref = state.refs[pose];
    if (ref.url) URL.revokeObjectURL(ref.url);
    ref.url = null; ref.blob = null; ref.saved = false;
  }
  function clearCaptureMemory() {
    revokeRef('seated'); revokeRef('standing');
    state.video = null; state.chunks = []; state.result = null; state.saved = false;
    state.attemptStart = null; state.stands = 0; state.demoStanding = false;
  }

  function cameraSupported() {
    return !!(navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === 'function');
  }
  function recorderSupported() {
    return typeof window.MediaRecorder === 'function';
  }
  function pickMime() {
    if (!recorderSupported() || typeof MediaRecorder.isTypeSupported !== 'function') return '';
    return MIME_CANDIDATES.find((m) => MediaRecorder.isTypeSupported(m)) || '';
  }
  function consentGiven() { return el.consent.checked; }

  function confirmDialog(title, text, okLabel) {
    el.confirmTitle.textContent = title;
    el.confirmText.textContent = text;
    el.confirmOk.textContent = okLabel;
    if (typeof el.confirmDialog.showModal !== 'function') {
      return Promise.resolve(window.confirm(title + '\n\n' + text));
    }
    return new Promise((resolve) => {
      const onClose = () => {
        el.confirmDialog.removeEventListener('close', onClose);
        resolve(el.confirmDialog.returnValue === 'ok');
      };
      el.confirmDialog.addEventListener('close', onClose);
      el.confirmDialog.returnValue = 'cancel';
      el.confirmDialog.showModal();
    });
  }

  // ---------------------------------------------------------------- render
  function currentView() {
    if (state.mode === 'camera' && !state.stream && ['sitting', 'standing', 'ready'].includes(state.step)) return 'cameraOff';
    return state.step;
  }

  function renderSteps(stepNo) {
    el.steps.querySelectorAll('li').forEach((li) => {
      const n = Number(li.dataset.step);
      const dot = li.querySelector('.step-dot');
      li.classList.toggle('done', n < stepNo);
      if (n === stepNo) li.setAttribute('aria-current', 'step'); else li.removeAttribute('aria-current');
      dot.textContent = n < stepNo ? '✓' : String(n);
    });
  }

  function renderViewport() {
    const inAttempt = state.step === 'attempt';
    const camera = state.mode === 'camera';
    const showVideo = camera && !!state.stream && state.step !== 'finished' && state.step !== 'intro';
    const showArt = !camera || state.step === 'intro';
    const showOff = camera && !showVideo && state.step !== 'intro';

    el.cameraVideo.hidden = !showVideo;
    el.demoArt.hidden = !showArt;
    el.viewportOff.hidden = !showOff;
    el.viewport.dataset.view = showVideo ? 'camera' : showArt ? 'demo' : 'off';

    // Illustration pose
    const standing = !camera && (state.step === 'standing' || (inAttempt && state.demoStanding));
    el.demoArt.classList.toggle('standing', standing);
    el.demoArt.setAttribute('aria-label', standing
      ? 'Illustration of an older adult standing upright in front of a wooden chair with arms crossed over the chest'
      : 'Illustration of an older adult seated on a wooden chair with arms crossed over the chest, feet flat on the floor');

    // Label and chip
    el.modeChip.classList.remove('amber', 'mint', 'recording', 'dot');
    if (showVideo) {
      el.viewportLabel.textContent = 'Your camera';
      if (inAttempt) { el.modeChip.textContent = 'Recording'; el.modeChip.classList.add('recording', 'dot'); }
      else { el.modeChip.textContent = 'Camera on · Recording off'; el.modeChip.classList.add('mint', 'dot'); }
      el.viewportCaption.textContent = inAttempt
        ? 'Recording to this browser only. Nothing is analysed or uploaded.'
        : 'Live preview from your camera. Nothing is saved until you press Save or Start.';
    } else if (showArt) {
      el.viewportLabel.textContent = 'Sample camera view';
      el.modeChip.textContent = camera ? 'Camera not on yet' : 'Example mode';
      el.modeChip.classList.add('amber', 'dot');
      el.viewportCaption.textContent = 'Synthetic illustration for demonstration only. Not a photo of a real patient.';
    } else {
      el.viewportLabel.textContent = 'Your camera';
      el.modeChip.textContent = 'Camera off';
      el.viewportCaption.textContent = '';
      el.viewportOffText.textContent = state.step === 'finished'
        ? 'Your photos and video are held in this tab until you save or delete them.'
        : 'Nothing is being shown or recorded.';
    }

    // Camera strip: consent + off button
    el.cameraStrip.hidden = !(camera && state.step !== 'finished');
    el.cameraOff.hidden = !(state.stream && !inAttempt);
    el.consent.disabled = inAttempt;
    el.cameraStripText.textContent = inAttempt
      ? 'Recording. Use Stop or I need a break to end the attempt.'
      : state.stream
        ? 'Preview only until you tick the box and press Save or Start.'
        : 'Camera starts only when you choose it. Preview only until you tick the box and press Save or Start.';
  }

  function renderRefs() {
    const camera = state.mode === 'camera';
    const order = { seated: 'sitting', standing: 'standing' };
    Object.keys(order).forEach((pose) => {
      const card = pose === 'seated' ? el.refSeated : el.refStanding;
      const ref = state.refs[pose];
      const img = card.querySelector('img');
      const art = card.querySelector('.reference-art');
      const badge = card.querySelector('.ref-badge');
      const status = card.querySelector('.ref-status');
      const isCurrent = state.step === order[pose];

      if (ref.saved) {
        card.dataset.status = 'saved';
        badge.textContent = '✓ Saved';
        if (camera && ref.url) { img.src = ref.url; img.hidden = false; art.hidden = true; status.textContent = 'Saved for review · not yet accepted'; }
        else { img.hidden = true; art.hidden = false; status.textContent = 'Saved for review (example) · illustration'; }
      } else {
        img.hidden = true; art.hidden = false;
        if (img.src) img.removeAttribute('src');
        const seatedFirst = pose === 'standing' && !state.refs.seated.saved;
        card.dataset.status = isCurrent ? 'next' : seatedFirst ? 'later' : 'next';
        badge.textContent = isCurrent ? 'Next' : seatedFirst ? 'Later' : 'Next';
        status.textContent = camera ? 'Example of the pose · illustration' : 'Example pose · illustration';
      }
    });
  }

  function renderStands() {
    el.standLabel.textContent = 'Stand ' + state.stands + ' of 5';
    Array.from(el.standDots.children).forEach((dot, i) => dot.classList.toggle('on', i < state.stands));
  }

  function renderFinished() {
    const r = state.result || { status: 'interrupted', example: state.mode !== 'camera' };
    const interrupted = r.status === 'interrupted';
    const example = !!r.example;
    el.stepKicker.textContent = interrupted ? '04 / Stopped' : '04 / All done';
    el.subheading.textContent = interrupted ? 'The check stopped early. That’s okay.' : 'All done for today.';

    if (example) {
      el.stepTitle.textContent = interrupted ? 'The example stopped early.' : 'That’s the whole check.';
      el.stepText.textContent = interrupted
        ? 'In a real check this attempt would be marked as interrupted, not scored. Nothing was recorded in this example.'
        : 'In a real check, your two position photos and the video would be kept in this browser for your clinician to look at. Nothing was recorded in this example.';
      el.resultLine.textContent = interrupted ? 'Example · interrupted · nothing recorded' : 'Example complete · nothing recorded';
      el.savedState.textContent = 'Nothing can be saved from Example mode. Choose “Use my camera” after starting again to make a real capture.';
      el.saveLocal.hidden = true; el.openClinician.hidden = true; el.retentionNote.hidden = true; el.deleteLocal.hidden = true;
      el.demoClinicianLink.hidden = false;
      return;
    }

    el.stepTitle.textContent = interrupted ? 'You stopped early. That’s okay.' : 'Thank you. That’s the whole check.';
    el.stepText.textContent = interrupted
      ? 'The attempt is marked as interrupted and is not scored. Your photos and the video so far are held in this tab. Nothing has been sent anywhere.'
      : 'Your two position photos and the video are held in this tab. Nothing has been analysed or sent anywhere. Save them below if you want them kept for local review.';
    el.resultLine.textContent = (interrupted ? 'Interrupted' : 'Recorded') + ' · not scored · not yet reviewed';
    const hasVideo = !!(state.video && state.video.size > 0);
    const hasRefs = state.refs.seated.blob && state.refs.standing.blob;
    el.demoClinicianLink.hidden = true;
    if (state.saved) {
      el.savedState.textContent = 'Saved in this browser for local review.';
      el.saveLocal.hidden = true; el.openClinician.hidden = false; el.retentionNote.hidden = false; el.deleteLocal.hidden = false;
    } else if (hasVideo && hasRefs) {
      el.savedState.textContent = 'Held in this tab only. Not saved yet. Closing the tab discards it.';
      el.saveLocal.hidden = false; el.saveLocal.disabled = false; el.openClinician.hidden = true; el.retentionNote.hidden = true; el.deleteLocal.hidden = true;
    } else {
      el.savedState.textContent = hasVideo
        ? 'One of the position photos is missing, so there is nothing complete to save.'
        : 'The recording is empty, so there is nothing to save. Start again to try once more, or use Example mode.';
      el.saveLocal.hidden = true; el.openClinician.hidden = true; el.retentionNote.hidden = true; el.deleteLocal.hidden = true;
    }
  }

  function render() {
    const view = currentView();
    const camera = state.mode === 'camera';
    const copy = COPY[view] || COPY[state.step];
    document.body.classList.toggle('active-check', ['sitting', 'standing', 'ready', 'attempt'].includes(state.step));

    // Action groups
    ['actIntro', 'actSitting', 'actStanding', 'actReady', 'actAttempt', 'actCameraOff', 'actFinished'].forEach((id) => { el[id].hidden = true; });
    const group = { intro: 'actIntro', sitting: 'actSitting', standing: 'actStanding', ready: 'actReady', attempt: 'actAttempt', cameraOff: 'actCameraOff', finished: 'actFinished' }[view];
    el[group].hidden = false;

    // Steps + heading copy
    renderSteps(view === 'finished' ? 4 : COPY[state.step].step);
    if (view === 'finished') {
      renderFinished();
    } else {
      el.subheading.textContent = COPY[state.step].sub;
      el.stepKicker.textContent = copy.kicker;
      el.stepTitle.textContent = copy.title;
      el.stepText.textContent = copy.text;
    }

    // Mode choice UI
    el.modeExample.closest('.mode-opt').classList.toggle('selected', !camera);
    el.modeCamera.closest('.mode-opt').classList.toggle('selected', camera);
    el.startBtn.textContent = camera ? 'Turn on my camera' : 'Start example';
    el.modeExplain.textContent = camera
      ? 'Your browser will ask permission for the camera. You see a live preview only. Nothing is captured until you tick the consent box and press Save or Start. No upload, no automatic analysis.'
      : 'In Example mode nothing is captured and nothing can be saved. You can switch to your camera by starting again.';

    // Consent gating for real captures
    const needConsent = camera && !consentGiven();
    el.saveSeated.disabled = needConsent;
    el.saveStanding.disabled = needConsent;
    el.consentHintSeated.hidden = !needConsent;
    el.consentHintStanding.hidden = !needConsent;
    const noRecorder = camera && !recorderSupported();
    el.startAttempt.disabled = needConsent || noRecorder;
    el.consentHintAttempt.hidden = !needConsent;
    if (view === 'ready' && noRecorder) {
      showError('This browser can’t record video, so the movement check can’t be captured here. Your position photos are still held in this tab. Try a current Chrome, Edge, Firefox or Safari, or use Example mode.');
    }

    // Attempt specifics
    el.standProgress.hidden = camera;
    el.finishAttempt.hidden = !camera;
    el.attemptNote.textContent = camera
      ? 'Recording only · your clinician checks the movements.'
      : 'Example only · nothing is recorded. The illustration shows each stand.';
    if (!camera) renderStands();

    // Step note
    const notes = {
      sitting: camera ? 'Saving takes one still photo from the preview. It is kept in this browser for your clinician to review; it is not accepted automatically.' : 'In the real check, Save takes one still photo for your clinician to review later.',
      standing: camera ? 'One more photo, standing. Both photos stay in this browser.' : 'The second photo is you standing, arms still crossed.',
      ready: 'Draft protocol pending clinician confirmation. This page records the attempt; it does not count, score or coach.',
      attempt: '',
      intro: '',
      cameraOff: '',
      finished: ''
    };
    el.stepNote.textContent = notes[view] || '';
    el.stepNote.hidden = !notes[view];

    // State line
    el.stateLine.classList.remove('recording', 'camera');
    if (state.step === 'attempt' && camera) { el.stateLine.textContent = 'Camera on · Recording'; el.stateLine.classList.add('recording'); }
    else if (state.step === 'attempt') { el.stateLine.textContent = 'Example mode · Simulated attempt · Not recording'; }
    else if (camera && state.stream) { el.stateLine.textContent = 'Camera on · Recording off'; el.stateLine.classList.add('camera'); }
    else if (camera) { el.stateLine.textContent = 'Camera off · Not recording'; }
    else { el.stateLine.textContent = 'Example mode · Not recording'; }

    // Footer controls
    const running = ['sitting', 'standing', 'ready', 'attempt'].includes(state.step);
    el.stopBtn.disabled = !running;
    el.breakBtn.disabled = !running;
    el.stopBtn.title = running ? '' : 'Nothing is running';
    el.breakBtn.title = running ? '' : 'Nothing is running';
    if (!['sitting', 'standing', 'ready'].includes(state.step)) el.breakNote.hidden = true;

    renderViewport();
    renderRefs();
  }

  function go(step) {
    const from = state.step;
    state.step = step;
    el.breakNote.hidden = true;
    showError('');
    stopSpeaking();
    render();
    const copy = step === 'finished' ? el.stepTitle.textContent : (COPY[currentView()] || COPY[step]).title;
    announce(copy);
    // On narrow screens the Start button sits below the viewport; bring the viewport back into view once.
    if (from === 'intro' && step === 'sitting' && window.matchMedia('(max-width: 920px)').matches) {
      el.viewport.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }
  }

  // ----------------------------------------------------------- read aloud
  const speechOK = 'speechSynthesis' in window && typeof window.SpeechSynthesisUtterance === 'function';
  if (!speechOK) el.readAloud.hidden = true;
  function stopSpeaking() {
    if (!speechOK) return;
    window.speechSynthesis.cancel();
    el.readAloud.setAttribute('aria-pressed', 'false');
    el.readAloudLabel.textContent = 'Read instructions aloud';
  }
  el.readAloud.addEventListener('click', () => {
    if (!speechOK) return;
    if (window.speechSynthesis.speaking) { stopSpeaking(); return; }
    const parts = [el.stepTitle.textContent, el.stepText.textContent];
    if (!el.stepNote.hidden) parts.push(el.stepNote.textContent);
    const u = new SpeechSynthesisUtterance(parts.join(' '));
    u.lang = 'en';
    u.rate = 0.95;
    u.onend = u.onerror = () => { el.readAloud.setAttribute('aria-pressed', 'false'); el.readAloudLabel.textContent = 'Read instructions aloud'; };
    el.readAloud.setAttribute('aria-pressed', 'true');
    el.readAloudLabel.textContent = 'Stop reading';
    window.speechSynthesis.speak(u);
  });

  // ------------------------------------------------------------ large text
  const LT_KEY = 'sh-5xsts-large-text';
  function setLargeText(on) {
    document.documentElement.classList.toggle('large-text', on);
    el.largeText.setAttribute('aria-pressed', String(on));
    try { if (on) localStorage.setItem(LT_KEY, '1'); else localStorage.removeItem(LT_KEY); } catch (e) { /* storage blocked; preference just won't persist */ }
  }
  try { setLargeText(localStorage.getItem(LT_KEY) === '1'); } catch (e) { /* ignore */ }
  el.largeText.addEventListener('click', () => setLargeText(!document.documentElement.classList.contains('large-text')));

  // ------------------------------------------------------------- camera
  async function openCamera() {
    const request = ++cameraRequest;
    if (!cameraSupported()) {
      throw new Error('This browser can’t open a camera on this page. Open the local preview in a supported browser, or use Example mode.');
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    } catch (err) {
      const name = err && err.name;
      if (name === 'NotAllowedError' || name === 'SecurityError') throw new Error('Camera permission was refused. Allow the camera for this site in your browser settings and try again, or use Example mode.');
      if (name === 'NotFoundError' || name === 'OverconstrainedError') throw new Error('No camera was found on this device. You can use Example mode instead.');
      if (name === 'NotReadableError' || name === 'AbortError') throw new Error('The camera is busy or unavailable, often because another app is using it. Close that app and try again.');
      throw new Error('The camera could not be started' + (err && err.message ? ': ' + err.message : '.') );
    }
    if (request !== cameraRequest || state.mode !== 'camera') {
      stream.getTracks().forEach(track => track.stop());
      throw new Error('Camera request cancelled.');
    }
    state.stream = stream;
    el.cameraVideo.srcObject = stream;
    el.cameraVideo.hidden = false;
    try { await el.cameraVideo.play(); } catch (e) { /* autoplay may be blocked until user gesture; the click that got us here counts */ }
    if (request !== cameraRequest) {
      stream.getTracks().forEach(track => track.stop());
      throw new Error('Camera request cancelled.');
    }
    const track = stream.getVideoTracks()[0];
    if (track) track.addEventListener('ended', onTrackEnded, { once: true });
  }

  function onTrackEnded() {
    if (!state.stream) return;
    if (state.step === 'attempt' && state.mode === 'camera') {
      endAttempt('interrupted', 'The camera stopped during the attempt.');
      return;
    }
    stopTracks();
    render();
    showError('Your camera stopped. Turn it back on to continue.');
    announce('Your camera stopped.');
  }

  function snapshotBlob() {
    return new Promise((resolve, reject) => {
      const v = el.cameraVideo;
      if (!state.stream || !v.videoWidth || !v.videoHeight) {
        reject(new Error('The camera picture isn’t ready yet. Wait a moment and try again.'));
        return;
      }
      const c = el.snapshotCanvas;
      c.width = v.videoWidth; c.height = v.videoHeight;
      const ctx = c.getContext('2d');
      ctx.drawImage(v, 0, 0, c.width, c.height);
      c.toBlob((blob) => {
        if (blob && blob.size > 0) resolve(blob); else reject(new Error('The photo could not be captured. Try again.'));
      }, 'image/jpeg', 0.92);
    });
  }

  async function saveReference(pose) {
    showError('');
    const ref = state.refs[pose];
    if (state.mode === 'camera') {
      if (!consentGiven()) { showError('Tick the consent box under the camera view before saving a photo.'); return false; }
      try {
        const blob = await snapshotBlob();
        revokeRef(pose);
        ref.blob = blob; ref.url = URL.createObjectURL(blob); ref.saved = true;
      } catch (err) { showError(err.message); return false; }
    } else {
      ref.saved = true;
    }
    return true;
  }

  // ------------------------------------------------------------- attempt
  function startDemoAttempt() {
    state.stands = 0; state.demoStanding = false;
    for (let i = 0; i < 5; i++) {
      later(() => { state.stands = i + 1; state.demoStanding = true; renderStands(); renderViewport(); announce('Stand ' + state.stands + ' of 5'); }, DEMO_STANDS_MS[i]);
      if (i < 4) later(() => { state.demoStanding = false; renderViewport(); }, DEMO_SEATED_MS[i]);
    }
    later(() => endAttempt('recorded-unscored', 'Example finished.'), DEMO_TOTAL_MS);
  }

  function startRealAttempt() {
    if (!state.stream) { showError('The camera is off. Turn it back on before starting.'); return false; }
    if (!consentGiven()) { showError('Tick the consent box under the camera view before recording.'); return false; }
    if (!recorderSupported()) { showError('This browser can’t record video. Use Example mode or another browser.'); return false; }
    const mime = pickMime();
    let rec;
    try {
      rec = mime ? new MediaRecorder(state.stream, { mimeType: mime }) : new MediaRecorder(state.stream);
    } catch (err) {
      showError('Recording could not start' + (err && err.message ? ': ' + err.message : '.') + ' Try another browser or use Example mode.');
      return false;
    }
    state.chunks = [];
    rec.ondataavailable = (e) => { if (e.data && e.data.size > 0) state.chunks.push(e.data); };
    rec.onerror = () => {
      if (state.step === 'attempt') endAttempt('interrupted', 'Recording failed part-way through.');
    };
    state.recorder = rec;
    try {
      rec.start(1000);
    } catch (err) {
      state.recorder = null;
      showError('Recording could not start' + (err && err.message ? ': ' + err.message : '.'));
      return false;
    }
    state.attemptStart = performance.now();
    return true;
  }

  function stopRecorder() {
    const rec = state.recorder;
    state.recorder = null;
    if (!rec) return Promise.resolve();
    if (rec.state === 'inactive') return Promise.resolve();
    return new Promise((resolve) => {
      let done = false;
      const finish = () => { if (!done) { done = true; resolve(); } };
      rec.onstop = finish;
      window.setTimeout(finish, 3000); // never hang the UI on a recorder that won't fire onstop
      try { rec.stop(); } catch (e) { finish(); }
    });
  }

  async function endAttempt(status, reason) {
    if (state.step !== 'attempt' || state.attemptEnding) return;
    state.attemptEnding = true;
    clearTimers();
    const example = state.mode !== 'camera';
    let elapsedSeconds = null;
    if (!example) {
      elapsedSeconds = state.attemptStart == null ? 0 : Math.round((performance.now() - state.attemptStart) / 10) / 100;
      const rec = state.recorder;
      await stopRecorder();
      const type = (rec && rec.mimeType) || (state.chunks[0] && state.chunks[0].type) || 'video/webm';
      state.video = new Blob(state.chunks, { type });
      state.chunks = [];
      stopTracks();           // recording ended: release the camera; it never restarts on its own
    }
    state.result = { status, elapsedSeconds, reason, example };
    state.attemptEnding = false;
    go('finished');
    if (reason) announce(reason + ' ' + el.stepTitle.textContent);
  }

  // ---------------------------------------------------------- persistence
  function buildPackage() {
    return {
      schemaVersion: 1,
      source: 'local-camera',
      sessionId: 'local-' + Date.now(),
      createdAt: new Date().toISOString(),
      protocolId: PROTOCOL_ID,
      status: state.result.status === 'interrupted' ? 'interrupted' : 'recorded-unscored',
      elapsedSeconds: Number(state.result.elapsedSeconds) || 0,
      reviewStatus: 'not-reviewed',
      references: { seated: state.refs.seated.blob, standing: state.refs.standing.blob },
      video: state.video,
      notes: 'No automatic analysis. References pending clinician acceptance.'
    };
  }

  async function saveForReview() {
    showError('');
    if (!window.SHStore) { showError('Local storage script did not load, so nothing can be saved. Reload the page and try again.'); return; }
    if (state.mode !== 'camera' || !state.result || state.result.example) return;
    if (!state.video || !state.video.size || !state.refs.seated.blob || !state.refs.standing.blob) { showError('There is no complete capture to save.'); return; }
    el.saveLocal.disabled = true;
    try {
      let existing = null;
      try { existing = await SHStore.load(); } catch (e) { existing = null; }
      if (existing) {
        let when = '';
        try { when = existing.createdAt ? ' from ' + new Date(existing.createdAt).toLocaleString() : ''; } catch (e) { when = ''; }
        const ok = await confirmDialog(
          'Replace the saved capture?',
          'This browser already holds a capture' + when + (existing.status ? ' (' + existing.status + ')' : '') + '. Saving will replace it. The old one cannot be recovered.',
          'Replace it'
        );
        if (!ok) { el.saveLocal.disabled = false; announce('Kept the earlier capture. Nothing changed.'); return; }
      }
      await SHStore.save(buildPackage());
      state.saved = true;
      render();
      announce('Saved in this browser for local review.');
    } catch (err) {
      el.saveLocal.disabled = false;
      showError((err && err.message) || 'Saving failed.');
    }
  }

  async function deleteLocal() {
    showError('');
    const ok = await confirmDialog(
      'Delete this capture?',
      'This removes the two photos and the video from this browser’s local review storage and from this page. This cannot be undone.',
      'Delete'
    );
    if (!ok) { announce('Nothing was deleted.'); return; }
    try {
      if (window.SHStore) await SHStore.clear();
    } catch (err) {
      showError((err && err.message) || 'Could not clear local storage.');
      return;
    }
    clearTimers(); stopTracks(); clearCaptureMemory();
    go('intro');
    announce('Deleted from this browser. Back at the start.');
  }

  // --------------------------------------------------------------- events
  function onModeChange() {
    stopTracks();
    state.mode = el.modeCamera.checked ? 'camera' : 'example';
    showError('');
    render();
  }
  el.modeExample.addEventListener('change', onModeChange);
  el.modeCamera.addEventListener('change', onModeChange);
  el.consent.addEventListener('change', () => { showError(''); render(); });

  el.startBtn.addEventListener('click', async () => {
    showError('');
    clearCaptureMemory();
    if (state.mode === 'camera') {
      el.startBtn.disabled = true;
      try {
        await openCamera();
        go('sitting');
      } catch (err) {
        stopTracks();
        showError(err.message);
        announce(err.message);
      } finally {
        el.startBtn.disabled = false;
      }
    } else {
      go('sitting');
    }
  });

  el.cameraOn.addEventListener('click', async () => {
    showError('');
    el.cameraOn.disabled = true;
    try { await openCamera(); render(); announce('Camera is on. Recording off.'); }
    catch (err) { stopTracks(); showError(err.message); }
    finally { el.cameraOn.disabled = false; }
  });

  el.cameraOff.addEventListener('click', () => {
    if (state.step === 'attempt') return;
    stopTracks();
    render();
    announce('Camera turned off.');
  });

  el.saveSeated.addEventListener('click', async () => {
    el.saveSeated.disabled = true;
    const ok = await saveReference('seated');
    el.saveSeated.disabled = false;
    if (ok) { go('standing'); announce('Sitting position saved for review. ' + COPY.standing.title); }
  });

  el.saveStanding.addEventListener('click', async () => {
    el.saveStanding.disabled = true;
    const ok = await saveReference('standing');
    el.saveStanding.disabled = false;
    if (ok) { go('ready'); announce('Standing position saved for review. ' + COPY.ready.title); }
  });

  el.retakeSeated.addEventListener('click', () => { revokeRef('seated'); go('sitting'); });
  el.retakeRefs.addEventListener('click', () => { revokeRef('seated'); revokeRef('standing'); go('sitting'); });

  el.startAttempt.addEventListener('click', () => {
    showError('');
    if (state.mode === 'camera') {
      if (!startRealAttempt()) return;
      go('attempt');
    } else {
      go('attempt');
      startDemoAttempt();
    }
  });

  el.finishAttempt.addEventListener('click', () => endAttempt('recorded-unscored', 'You marked the attempt as finished.'));

  el.stopBtn.addEventListener('click', () => {
    if (state.step === 'attempt') { endAttempt('interrupted', 'You pressed Stop.'); return; }
    if (['sitting', 'standing', 'ready'].includes(state.step)) {
      clearTimers(); stopTracks(); clearCaptureMemory();
      go('intro');
      announce('Stopped. Nothing was recorded or saved. Back at the start.');
    }
  });

  el.breakBtn.addEventListener('click', () => {
    if (state.step === 'attempt') { endAttempt('interrupted', 'You asked for a break.'); return; }
    if (['sitting', 'standing', 'ready'].includes(state.step)) {
      el.breakNote.hidden = false;
      announce(el.breakNote.textContent);
    }
  });

  el.restart.addEventListener('click', () => {
    clearTimers(); stopTracks(); clearCaptureMemory();
    go('intro');
  });

  el.saveLocal.addEventListener('click', saveForReview);
  el.deleteLocal.addEventListener('click', deleteLocal);

  // Release the camera and recorder if the page is hidden/unloaded. In-memory blobs are lost with the tab; saved ones are in IndexedDB.
  window.addEventListener('pagehide', () => {
    clearTimers();
    if (state.recorder && state.recorder.state !== 'inactive') { try { state.recorder.stop(); } catch (e) { /* ignore */ } }
    stopTracks();
    if (speechOK) window.speechSynthesis.cancel();
  });

  // ----------------------------------------------------------------- init
  state.mode = el.modeCamera.checked ? 'camera' : 'example';
  el.consent.checked = false;
  render();
})();
