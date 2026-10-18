(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = text => String(text).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const reps = [
    {n:1,start:0,stand:1.5,seat:2.8}, {n:2,start:2.8,stand:4.5,seat:5.8},
    {n:3,start:5.8,stand:7.6,seat:9}, {n:4,start:9,stand:10.5,seat:11.8},
    {n:5,start:11.8,stand:14.2,seat:null}
  ];
  const sampleEvents = () => [
    {id:'arm',category:'movement',title:'Arm position differs',time:7.1,rep:3,status:'pending',description:'Illustrative wrist position differs from the crossed-arm reference. These are sample signals, not measurements extracted from the illustration.'},
    {id:'height',category:'movement',title:'Standing endpoint differs',time:14.2,rep:5,status:'pending',description:'Illustrative hip height reaches 0.88 of the reference range. This demonstrates a difference flag; it does not establish an incomplete clinical stand.'},
    {id:'gap',category:'quality',title:'Pose visibility gap',time:10.9,rep:4,status:'pending',description:'Required sample landmarks are unavailable from 10.8 to 11.2 seconds. No pose values or arm-position conclusion are shown in this interval.'}
  ];
  let mode='sample', t=7.1, duration=14.2, playing=false, lastFrame=0, playbackSpeed=1;
  let events=sampleEvents(), selectedEvent='arm', reference='seated', accepted={seated:false,standing:false};
  let audit=[], localPackage=null, objectURLs=[], diagram=false, toastTimer;
  const isGap = at => mode==='sample' && at>=10.8 && at<=11.2;
  function repAt(at) { return reps.find(r => at < (r.seat ?? Infinity)) || reps[4]; }
  function heightAt(at) {
    if (isGap(at)) return null;
    const r=repAt(at), maximum=r.n===5 ? .88 : 1;
    const q=at<=r.stand ? (at-r.start)/(r.stand-r.start) : 1-(at-r.stand)/(r.seat-r.stand);
    return maximum*(.5-.5*Math.cos(Math.PI*Math.max(0,Math.min(1,q))));
  }
  function phaseAt(at) {
    if(isGap(at)) return 'Not measurable';
    const r=repAt(at);
    if(at-r.start<.12) return 'Seated';
    if(Math.abs(at-r.stand)<.18) return 'Standing';
    return at<r.stand?'Rising':'Lowering';
  }
  const clock = seconds => `${String(Math.floor(seconds/60)).padStart(2,'0')}:${(seconds%60).toFixed(1).padStart(4,'0')}`;
  function toast(text) { clearTimeout(toastTimer); $('toast').textContent=text;$('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,4000); }
  function notice(text, error=false) { $('status-notice').textContent=text;$('status-notice').hidden=!text;$('status-notice').className=`notice${error?' error':''}`; }
  function releaseURLs() { objectURLs.forEach(URL.revokeObjectURL);objectURLs=[]; }
  function blobURL(blob) { const url=URL.createObjectURL(blob);objectURLs.push(url);return url; }
  function setPlaying(value) {
    playing=value;lastFrame=performance.now();
    $('play').textContent=value?'Ⅱ':'▶';$('play').setAttribute('aria-label',value?'Pause playback':'Play playback');
    if(mode==='local') {
      if(value) $('local-video').play().catch(()=>{playing=false;renderTime();toast('Use the video controls to start this recording.');});
      else $('local-video').pause();
    }
  }
  function seek(value, stop=true) {
    t=Math.max(0,Math.min(duration,Number(value)||0));
    if(stop) setPlaying(false);
    if(mode==='local' && Math.abs($('local-video').currentTime-t)>.15) {
      try {$('local-video').currentTime=t;} catch { /* Keep the visible marker; metadata may still be loading. */ }
    }
    renderTime();
  }
  function drawPose(h) {
    if(h===null) { $('pose-svg').innerHTML='<text x="300" y="200" text-anchor="middle" fill="#687a6a" font-size="18">Pose unavailable</text>';return; }
    const mix=(a,b)=>a+(b-a)*h;
    const hip=[mix(260,293),mix(270,225)], knee=[mix(335,300),mix(278,292)], ankle=[315,365];
    const shoulder=[mix(247,286),mix(189,130)], head=[mix(246,285),mix(153,88)];
    const elbow=[shoulder[0]-31,shoulder[1]+48], wrist=[shoulder[0]+14,shoulder[1]+18];
    const otherElbow=[shoulder[0]+36,shoulder[1]+44], otherWrist=[shoulder[0]-15,shoulder[1]+15];
    if(t>=6.8 && t<7.4) {otherWrist[0]+=45;otherWrist[1]+=42;}
    const line=(a,b,color='#438676',width=5)=>`<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="${color}" stroke-width="${width}" stroke-linecap="round"/>`;
    $('pose-svg').innerHTML=`<path d="M80 370H520" stroke="#cbd5c4"/><path d="M210 350V270H290M210 270V205M280 270V350" fill="none" stroke="#c5b599" stroke-width="7" stroke-linecap="round"/><ellipse cx="300" cy="374" rx="90" ry="8" fill="#dce2d4"/>${line(shoulder,hip,'#2d6352',8)}${line(hip,knee)}${line(knee,ankle)}${line(shoulder,elbow)}${line(elbow,wrist)}${line(shoulder,otherElbow)}${line(otherElbow,otherWrist,t>=6.8&&t<7.4?'#b4873b':'#438676')}<circle cx="${head[0]}" cy="${head[1]}" r="24" fill="#d8e3cc" stroke="#438676" stroke-width="3"/>${[shoulder,hip,knee,ankle,elbow,wrist,otherElbow,otherWrist].map(p=>`<circle cx="${p[0]}" cy="${p[1]}" r="6" fill="#f6f9ee" stroke="#438676" stroke-width="2"/>`).join('')}<text x="300" y="409" text-anchor="middle" fill="#6b7a68" font-family="Segoe UI, sans-serif" font-size="11">Synthetic diagram · normalized view, not a second camera</text>`;
  }
  function drawChart() {
    const x=value=>65+value/duration*684, y=value=>172-value*124;
    let path='', previousValid=false;
    for(let i=0;i<=284;i++) {
      const at=i/20,h=heightAt(at);
      if(h===null){previousValid=false;continue;}
      path+=`${previousValid?'L':'M'}${x(at).toFixed(2)},${y(h).toFixed(2)} `;previousValid=true;
    }
    const h=heightAt(t);
    $('chart').innerHTML=`<rect x="${x(10.8)}" y="30" width="${x(11.2)-x(10.8)}" height="144" fill="#e4e8de"/><text x="16" y="51" fill="#71816c" font-size="9">Stand</text><text x="16" y="175" fill="#71816c" font-size="9">Sit</text>${[0,1].map(v=>`<line x1="65" y1="${y(v)}" x2="749" y2="${y(v)}" stroke="${reference===(v?'standing':'seated')?'#668c70':'#b0c2ae'}" stroke-dasharray="5 5"/>`).join('')}<path d="${path}" stroke="#2b6551" stroke-width="2.6" fill="none" stroke-linecap="round"/><line x1="${x(t)}" x2="${x(t)}" y1="29" y2="182" stroke="#b68138" stroke-dasharray="3 4"/>${h===null?'':`<circle cx="${x(t)}" cy="${y(h)}" r="4.5" fill="#b68138" stroke="#fff" stroke-width="2"/>`}${[0,2,4,6,8,10,12,14].map(v=>`<text x="${x(v)}" y="198" text-anchor="middle" font-size="9" fill="#6a7c67">${v}</text>`).join('')}<text x="405" y="215" text-anchor="middle" font-size="9" fill="#6a7c67">Time (seconds) · illustrative data</text>`;
    $('chart-value').textContent=h===null?'Not measurable':`${h.toFixed(2)} rel.`;
  }
  function renderTime() {
    $('scrubber').value=t;$('time-current').textContent=clock(t);$('time-total').textContent=clock(duration);
    $('play').textContent=playing?'Ⅱ':'▶';$('play').setAttribute('aria-label',playing?'Pause playback':'Play playback');
    if(mode==='sample') {
      const h=heightAt(t), rep=repAt(t);
      $('phase-label').textContent=phaseAt(t);$('quality-overlay').hidden=!isGap(t);
      $('sample-still').classList.toggle('standing',(h??0)>.55);
      $('sample-still').setAttribute('aria-label',`Synthetic ${h>.55?'standing':'seated'} illustration; example time ${t.toFixed(1)} seconds`);
      $('sample-still').style.opacity=isGap(t)?'.3':'1';
      document.querySelectorAll('[data-rep]').forEach(button=>button.classList.toggle('active',Number(button.dataset.rep)===rep.n));
      document.querySelectorAll('#rep-table tr').forEach(row=>row.classList.toggle('selected',Number(row.dataset.row)===rep.n));
      drawChart();if(diagram) drawPose(h);
    } else {$('phase-label').textContent='Unscored recording';$('quality-overlay').hidden=true;}
  }
  function selectReference(value) {
    reference=value;
    for(const pose of ['seated','standing']) {
      $(`reference-${pose}`).classList.toggle('selected',pose===value);$(`reference-${pose}`).setAttribute('aria-pressed',String(pose===value));
      $(`${pose}-state`).textContent=accepted[pose]?'Accepted for review':mode==='sample'?'Sample reference':'Pending acceptance';
    }
    $('reference-description').textContent=value==='seated'?'Compare seated endpoints with the sitting reference.':'Compare standing endpoints with the standing reference.';
    $('accept-reference').textContent=accepted[value]?'Undo reference acceptance':`Accept ${value==='seated'?'sitting':'standing'} reference`;
    if(mode==='sample') drawChart();
  }
  function selectEvent(id, move=true) {selectedEvent=id;const event=events.find(e=>e.id===id);if(event&&move)seek(event.time);renderEvents();}
  function renderEvents() {
    $('event-list').innerHTML=events.map(event=>`<button class="event-item ${event.category==='quality'?'quality':''} ${event.id===selectedEvent?'active':''}" data-event="${esc(event.id)}"><span class="event-dot"></span><span><strong>${esc(event.title)}</strong><small>${event.rep?`Rep ${event.rep} · `:''}${event.time.toFixed(1)} s · ${event.category==='quality'?'Visibility':event.category==='manual'?'Manual':'Movement'}</small></span><span class="decision-label">${esc(event.status)}</span></button>`).join('');
    const event=events.find(e=>e.id===selectedEvent);
    $('event-detail').hidden=!event;
    if(event) {
      $('event-kind').textContent=event.category==='quality'?'MEASUREMENT QUALITY':event.category==='manual'?'MANUAL OBSERVATION':'MOVEMENT OBSERVATION';
      $('event-title').textContent=event.title;$('event-meta').textContent=`${event.rep?`Rep ${event.rep} · `:''}${event.time.toFixed(1)} s`;
      $('event-description').textContent=event.description;
      $('confirm-event').textContent=event.category==='quality'?'Acknowledge':'Confirm';
      $('confirm-event').hidden=event.status!=='pending';$('dismiss-event').hidden=event.status!=='pending';$('reset-event').hidden=event.status==='pending';
      $('event-decision').textContent=event.status==='pending'?'Awaiting review.':`Review: ${event.status}. The original observation is preserved.`;
    }
    const pending=events.filter(e=>e.category!=='quality'&&e.status==='pending').length;
    $('metric-review').textContent=pending;$('pending-badge').textContent=`${pending} pending`;
    $('movement-lane').innerHTML=events.filter(e=>e.category!=='quality').map(e=>`<button data-event="${esc(e.id)}" style="left:${e.time/duration*100}%" aria-label="${esc(e.title)} at ${e.time.toFixed(1)} seconds"></button>`).join('');
    $('quality-lane').innerHTML=events.filter(e=>e.category==='quality').map(e=>`<button data-event="${esc(e.id)}" class="gap-marker" style="left:${e.time/duration*100}%" aria-label="${esc(e.title)} at ${e.time.toFixed(1)} seconds"></button>`).join('');
    renderReps();
  }
  function renderReps() {
    if(mode!=='sample') return;
    $('rep-table').innerHTML=reps.map(rep=>{
      const event=events.find(e=>e.rep===rep.n),selected=repAt(t).n===rep.n;
      return `<tr data-row="${rep.n}" class="${selected?'selected':''}"><td><button data-rep="${rep.n}" aria-label="Review repetition ${rep.n}">${String(rep.n).padStart(2,'0')} ↗</button></td><td>${(rep.stand-rep.start).toFixed(1)}</td><td>${rep.seat?(rep.seat-rep.stand).toFixed(1):'—'}</td><td>${event?esc(event.category==='quality'?'Visibility gap':event.title):'None in sample'}</td><td>${event?`<span class="review-tag">${esc(event.status)}</span>`:'—'}</td></tr>`;
    }).join('');
  }
  function recordDecision(status) {
    const event=events.find(e=>e.id===selectedEvent);if(!event)return;
    const next=status==='confirmed'&&event.category==='quality'?'acknowledged':status;
    audit.push({at:new Date().toISOString(),eventId:event.id,previous:event.status,status:next});event.status=next;
    $('notes-status').textContent='Changes not saved';renderEvents();toast('Review decision updated.');
  }
  function renderMode() {
    const sample=mode==='sample';$('source-badge').textContent=sample?'Sample session':'Local capture · unscored';
    $('participant-label').textContent=sample?'Demo participant':'Local capture';
    $('sample-still').hidden=!sample||diagram;$('pose-svg').toggleAttribute('hidden',!sample||!diagram);$('local-video').hidden=sample;
    $('stage-label').textContent=sample?(diagram?'SYNTHETIC POSE DIAGRAM':'SYNTHETIC ILLUSTRATION'):'LOCAL VIDEO · NO AUTOMATIC ANALYSIS';
    $('pose-view').disabled=!sample;$('illustration-view').disabled=!sample;
    $('illustration-view').setAttribute('aria-pressed',String(!diagram));$('pose-view').setAttribute('aria-pressed',String(diagram));
    $('chart-wrap').hidden=!sample;$('chart-unavailable').hidden=sample;$('chart-value').hidden=!sample;
    $('rep-unavailable').hidden=sample;document.querySelector('.table-wrap').hidden=!sample;
    $('rep-segments').hidden=!sample;$('rep-subtitle').textContent=sample?'Illustrative timing · seconds':'Manual review required';
    $('metric-count').textContent=sample?'5':'—';$('metric-count-label').textContent=sample?'sample stands':'count not assessed';
    $('metric-time').textContent=duration.toFixed(1)+' s';$('metric-time-label').textContent=sample?'sample duration':'recorded elapsed time';
    $('metric-gap').textContent=sample?'1':'—';$('metric-gap-label').textContent=sample?'visibility gap':'quality not assessed';
    $('delete-local').hidden=sample;$('scrubber').max=duration;
    $('player-caption').textContent=sample?'Synthetic stills and sample signals demonstrate review. This is not recorded patient footage.':'Original local recording. References and repetitions require clinician review; no automatic score is available.';
    $('export-source').textContent=sample?'This report contains synthetic example measurements.':'This report contains your manual review of a local, unscored capture. It excludes patient imagery.';
    selectReference(reference);renderEvents();renderTime();
  }
  function loadSample() {
    if((mode==='local'||$('notes').value||audit.length)&&!confirm('Switch to the sample? Any review changes not saved will be discarded.'))return;
    setPlaying(false);$('local-video').removeAttribute('src');$('local-video').load();releaseURLs();
    mode='sample';duration=14.2;t=7.1;events=sampleEvents();selectedEvent='arm';accepted={seated:false,standing:false};audit=[];localPackage=null;diagram=false;
    $('notes').value='';$('notes-status').textContent='Unsaved · kept in this tab';
    for(const name of ['seated','standing']) {$(`reference-${name}-image`).style.backgroundImage='';$(`reference-${name}-image`).style.backgroundSize='';$(`reference-${name}-image`).style.backgroundPosition='';}
    notice('');renderMode();
  }
  async function loadLocal() {
    try {
      const data=await SHStore.load();
      if(!data){notice('No local capture is saved in this browser. Open the patient view, choose your camera, capture both references and save an attempt for local review.');return;}
      if(data.source!=='local-camera'||!(data.video instanceof Blob)||!data.video.size||!(data.references?.seated instanceof Blob)||!(data.references?.standing instanceof Blob))throw new Error('The saved package is incomplete. Capture and save a new attempt in the patient view.');
      if(($('notes').value||audit.length)&&!confirm('Open the local capture? Any unsaved review changes in this tab will be discarded.'))return;
      setPlaying(false);releaseURLs();localPackage=data;mode='local';duration=Number(data.elapsedSeconds)||1;t=0;diagram=false;
      const review=data.clinicianReview||{};events=Array.isArray(review.events)?review.events:[];audit=Array.isArray(review.audit)?review.audit:[];
      accepted=review.referencesAccepted||{seated:false,standing:false};selectedEvent=events[0]?.id||null;
      $('notes').value=review.notes||'';$('notes-status').textContent=review.savedAt?'Saved on this browser':'Review not yet saved';
      $('local-video').src=blobURL(data.video);
      for(const name of ['seated','standing']) {const node=$(`reference-${name}-image`);node.style.backgroundImage=`url("${blobURL(data.references[name])}")`;node.style.backgroundSize='contain';node.style.backgroundPosition='center';}
      notice(`Local capture · ${data.status==='interrupted'?'Interrupted attempt':'Recorded, unscored'} · retained in this browser until explicitly deleted. No automatic analysis or secure clinical record system is connected.`);
      renderMode();
    } catch(error){notice(error.message,true);}
  }
  $('play').onclick=()=>{if(t>=duration)seek(0);setPlaying(!playing);};
  $('scrubber').addEventListener('input',e=>seek(e.target.value));
  $('speed').onchange=e=>{playbackSpeed=Number(e.target.value);$('local-video').playbackRate=playbackSpeed;};
  $('chart').addEventListener('click',e=>{const rect=e.currentTarget.getBoundingClientRect();seek((((e.clientX-rect.left)/rect.width)*780-65)/684*duration);});
  document.addEventListener('click',e=>{
    const ev=e.target.closest('[data-event]');if(ev) selectEvent(ev.dataset.event);
    const rep=e.target.closest('[data-rep]');if(rep){const r=reps.find(x=>x.n===Number(rep.dataset.rep));if(r){seek(r.stand);const event=events.find(x=>x.rep===r.n);selectedEvent=event?.id||null;renderEvents();}}
    if(e.target.closest('[data-close]')) e.target.closest('dialog').close();
  });
  $('reference-seated').onclick=()=>selectReference('seated');$('reference-standing').onclick=()=>selectReference('standing');
  $('accept-reference').onclick=()=>{const previous=accepted[reference];accepted[reference]=!previous;audit.push({at:new Date().toISOString(),reference,previous,accepted:!previous});selectReference(reference);$('notes-status').textContent='Changes not saved';};
  $('illustration-view').onclick=()=>{diagram=false;renderMode();};$('pose-view').onclick=()=>{diagram=true;renderMode();};
  $('confirm-event').onclick=()=>recordDecision('confirmed');$('dismiss-event').onclick=()=>recordDecision('dismissed');$('reset-event').onclick=()=>recordDecision('pending');
  $('protocol-open').onclick=()=>$('protocol-dialog').showModal();$('export-open').onclick=()=>$('export-dialog').showModal();
  $('notes').addEventListener('input',()=>$('notes-status').textContent='Changes not saved');
  const reviewData=()=>({savedAt:new Date().toISOString(),notes:$('notes').value,referencesAccepted:{...accepted},events:structuredClone(events),audit:structuredClone(audit)});
  $('save-review').onclick=async()=>{
    if(mode==='sample'){$('notes-status').textContent='Sample review kept in this tab';toast('Sample review updated in this tab. Export to keep a copy.');return;}
    try {
      const latest=await SHStore.load();
      if(!latest||latest.sessionId!==localPackage.sessionId)throw new Error('The saved capture changed or was deleted in another tab. Open the current local capture before saving a review.');
      localPackage={...localPackage,clinicianReview:reviewData()};await SHStore.save(localPackage);$('notes-status').textContent='Saved on this browser';toast('Review saved with the local capture.');
    }catch(error){notice(error.message,true);}
  };
  $('export-confirm').onclick=()=>{
    const report={schemaVersion:1,source:mode==='sample'?'synthetic-example':'local-camera',sessionId:mode==='sample'?'SAMPLE-5XSTS':localPackage.sessionId,protocolId:'DRAFT-CUE-TO-FIFTH-STAND',clinicalValidation:'not-established',completionTimeSeconds:null,recordedElapsedSeconds:mode==='local'?duration:null,sampleDurationSeconds:mode==='sample'?duration:null,repetitions:mode==='sample'?reps:null,attemptStatus:mode==='sample'?'illustrative':localPackage.status,imageryIncluded:false,review:reviewData()};
    SHStore.download(report,'secondhands-review.json');$('export-dialog').close();toast('Review downloaded. Video and photos are excluded.');
  };
  $('add-observation').onclick=()=>{setPlaying(false);$('manual-time').textContent=`At ${t.toFixed(1)} seconds in ${mode==='sample'?'the sample':'the local recording'}.`;$('manual-text').value='';$('manual-dialog').showModal();};
  $('manual-form').onsubmit=e=>{e.preventDefault();const text=$('manual-text').value.trim();if(!text)return;const event={id:'manual-'+Date.now(),category:'manual',title:text.slice(0,65),time:t,rep:mode==='sample'?repAt(t).n:null,status:'confirmed',description:text};events.push(event);audit.push({at:new Date().toISOString(),eventId:event.id,status:'manual-added'});selectedEvent=event.id;$('manual-dialog').close();$('notes-status').textContent='Changes not saved';renderEvents();};
  $('load-local').onclick=loadLocal;$('reset-sample').onclick=loadSample;
  $('delete-local').onclick=async()=>{if(!confirm('Delete the saved video, reference photos and review from this browser? Downloaded copies are not deleted.'))return;try{await SHStore.clear();$('notes').value='';audit=[];mode='sample';loadSample();toast('Local capture and review deleted from this browser.');}catch(error){notice(error.message,true);}};
  $('local-video').addEventListener('timeupdate',()=>{if(mode==='local'){t=Math.min(duration,$('local-video').currentTime);renderTime();}});
  $('local-video').addEventListener('play',()=>{if(mode==='local'){playing=true;renderTime();}});
  $('local-video').addEventListener('pause',()=>{if(mode==='local'){playing=false;renderTime();}});
  $('local-video').addEventListener('ended',()=>{playing=false;renderTime();});
  $('local-video').addEventListener('error',()=>{if(mode==='local')notice('This browser could not play the saved recording. Its original package remains stored; try the browser used for capture.',true);});
  $('rep-segments').innerHTML=reps.map(r=>`<button data-rep="${r.n}" class="${r.n===3||r.n===5?'flagged':''}" aria-label="Seek to repetition ${r.n}">Rep ${r.n}</button>`).join('');
  function tick(now){if(playing&&mode==='sample'){t=Math.min(duration,t+(now-lastFrame)/1000*playbackSpeed);if(t>=duration)setPlaying(false);renderTime();}lastFrame=now;requestAnimationFrame(tick);}
  window.addEventListener('pagehide',()=>{setPlaying(false);releaseURLs();});
  renderMode();requestAnimationFrame(tick);
  if(new URLSearchParams(location.search).get('local')==='1')loadLocal();
})();
