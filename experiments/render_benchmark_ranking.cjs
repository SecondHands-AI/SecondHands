/** Build the evidence-ranking slide and a two-slide pitch deck, without inference.
 * npm install --prefix artifacts/benchmark-slide-tools pptxgenjs@4.0.1
 * node experiments/render_benchmark_ranking.cjs
 */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '..');
const pptxgen = require(path.join(root, 'artifacts/benchmark-slide-tools/node_modules/pptxgenjs'));
const out = path.join(root, 'Wiki/model-benchmark');
const data = JSON.parse(fs.readFileSync(path.join(out, 'results.json'), 'utf8'));
const { pptx: deck } = require('./render_benchmark_pitch.cjs');
const standalone = new pptxgen();
standalone.defineLayout({ name: 'PITCH', width: 16, height: 9 });
standalone.layout = 'PITCH';
standalone.author = 'SecondHands';
standalone.company = 'SecondHands';
standalone.subject = 'Joint-tracking evidence and unsupported or unrun catalog entries';
standalone.title = 'All 22 models: joint-tracking evidence and run limitations';
standalone.lang = 'en-US';
standalone.theme = { headFontFace: 'Aptos Display', bodyFontFace: 'Aptos', lang: 'en-US' };
deck.title = 'SecondHands model benchmark: evidence and model ranking';
const slides = [deck.addSlide(), standalone.addSlide()];
const colors = { bg: '0B111B', panel: '111D2B', line: '2A3A4F', text: 'E8EDF5', muted: 'ACBBD0', green: '73D9A3', blue: '8FC7FF', amber: 'F5C873', track: '263548' };
slides.forEach(slide => { slide.background = { color: colors.bg }; });
const parts = [];
const esc = value => String(value).replace(/[&<>\"]/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[char]));
const unit = px => px / 120;
function rect(x, y, w, h, color, radius = 0) {
  parts.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${radius}" fill="#${color}"/>`);
  slides.forEach(slide => slide.addShape(radius ? standalone.ShapeType.roundRect : standalone.ShapeType.rect, {
    x: unit(x), y: unit(y), w: unit(w), h: unit(h), radius: unit(radius),
    fill: { color }, line: { color, transparency: 100 }
  }));
}
function text(value, x, y, size, color = colors.text, bold = false, width = 1792) {
  parts.push(`<text x="${x}" y="${y}" font-size="${size}" font-weight="${bold ? 700 : 400}" fill="#${color}">${esc(value)}</text>`);
  slides.forEach(slide => slide.addText(value, { x: unit(x), y: unit(y - size * .89), w: unit(width), h: unit(size * 1.2),
    fontSize: size * .6, fontFace: 'Aptos', color, bold, margin: 0, valign: 'mid', paraSpaceAfterPt: 0 }));
}
const records = id => data.results.filter(result => result.model_id === id);
function observations(id, feature) {
  return records(id).filter(result => result.status === 'ok' && result.features[feature]?.status === 'detected' && result.features[feature]?.count > 0).length;
}
function guardReason(id) {
  const raw = records(id).find(result => result.status === 'not_run')?.error;
  const match = raw?.match(/(\{.*\})/);
  if (!match) throw new Error(`Missing memory guard evidence: ${id}`);
  const guard = JSON.parse(match[1]);
  if (guard.fits_guard !== false) throw new Error(`Memory guard no longer applies: ${id}`);
  return `Guard: ${(guard.required_free_ram_bytes / 1024 ** 3).toFixed(2)} GiB est. > ${(guard.free_ram_bytes / 1024 ** 3).toFixed(2)} GiB free`;
}
const groups = [
  [
    { id: 'mediapipe-pose-estimation', name: 'MediaPipe Pose Full', output: 'Joint coordinates', reason: 'Face/hand proxies; x64 emulation', ranked: true },
    { id: 'posenet-mobilenet', name: 'PoseNet MobileNet', output: 'Joint coordinates', reason: 'Face/hand proxies; native ARM64', ranked: true }
  ].sort((a, b) => observations(b.id, 'legs') - observations(a.id, 'legs') || observations(b.id, 'knees') - observations(a.id, 'knees')),
  [
    { id: 'mediapipe-face-detection', name: 'MediaPipe Face Detection', output: 'Face boxes', reason: `Faces: ${observations('mediapipe-face-detection', 'face')}/10; no knee/leg output` },
    { id: 'mediapipe-face-landmarker', name: 'MediaPipe Face Landmarker', output: 'Face landmarks', reason: `Faces: ${observations('mediapipe-face-landmarker', 'face')}/10; no knee/leg output` },
    { id: 'mediapipe-gesture-recognizer', name: 'MediaPipe Gesture Recognizer', output: 'Hand landmarks', reason: `Hands: ${observations('mediapipe-gesture-recognizer', 'hands')}/10; no knee/leg output` }
  ],
  [
    ['opengvlab--internvl3-1b', 'InternVL3 1B'], ['divyanshx11--jevision', 'JEVision 0.8B'],
    ['thaitea--laya-vision-201m', 'Laya Vision 201M'], ['mapika--decider-2b-vision', 'Mapika Decider 2B Vision'],
    ['apple--mobileclip2-s0', 'MobileCLIP2 S0'], ['google--siglip2-base-patch16-224', 'SigLIP2'],
    ['huggingfacetb--smolvlm-500m-instruct', 'SmolVLM 500M'], ['lmdhq-0420--vision-jev', 'Vision-Jev 0.8B']
  ].map(([id, name]) => ({ id, name, output: 'Semantic presence', reason: ['huggingfacetb--smolvlm-500m-instruct', 'lmdhq-0420--vision-jev'].includes(id)
    ? '40/40 yes answers; no coordinates' : 'Presence answers/scores; no coordinates' })),
  [
    { id: 'deeplabv3', name: 'DeepLabV3', output: 'Person mask', reason: 'No separate body-part classes or joints' },
    { id: 'mobilenet-v2', name: 'MobileNetV2', output: 'Image classes', reason: 'Whole-image labels; no joint coordinates' },
    { id: 'mobilenet-v3-small', name: 'MobileNetV3 Small', output: 'Image classes', reason: 'Whole-image labels; no joint coordinates' }
  ],
  [
    { id: 'hsemotion-efficientnet-b0', name: 'HSEmotion EfficientNet B0', output: 'Unsupported', reason: 'Needs face crop; predicts emotion', status: 'unsupported' },
    { id: 'convaiinnovations--laya', name: 'Laya 421M', output: 'Unsupported', reason: 'Text-only checkpoint; no image encoder', status: 'unsupported' },
    { id: 'convaiinnovations--laya-multilingual', name: 'Laya Multilingual 322M', output: 'Unsupported', reason: 'Text-only checkpoint; no image encoder', status: 'unsupported' },
    { id: 'cloudflare--clef-flash', name: 'Clef Flash 9B (BF16)', output: 'Not run', reason: guardReason('cloudflare--clef-flash'), status: 'not_run' },
    { id: 'landmark-classifier-proposed', name: 'MediaPipe-landmark classifier', output: 'Not run', reason: 'No trained checkpoint; proposal only', status: 'not_run' },
    { id: 'jwuthrich--selfjev-4b-vision', name: 'SelfJev 4B Vision (FP32)', output: 'Not run', reason: guardReason('jwuthrich--selfjev-4b-vision'), status: 'not_run' }
  ]
];
const rows = groups.flat();
const ids = new Set(rows.map(row => row.id));
if (rows.length !== 22 || ids.size !== data.models.length || data.models.some(model => !ids.has(model.id))) throw new Error('Slide must include every catalog entry exactly once.');
if (data.summary.dispositions.ok !== 160 || data.summary.dispositions.unsupported !== 30 || data.summary.dispositions.not_run !== 30 || data.summary.dispositions.error !== 0) throw new Error('Review the changed trial dispositions before regenerating.');
for (const row of rows) {
  if (records(row.id).length !== 10 || records(row.id).some(result => result.status !== (row.status || 'ok'))) throw new Error(`Unexpected results for ${row.id}`);
}
for (const id of ['huggingfacetb--smolvlm-500m-instruct', 'lmdhq-0420--vision-jev']) {
  const positive = records(id).reduce((sum, result) => sum + Object.values(result.features).filter(feature => feature.status === 'detected').length, 0);
  if (positive !== 40) throw new Error(`Review changed semantic results: ${id}`);
}

text('SECONDHANDS', 64, 49, 28, colors.text, true, 350);
text('MODEL EVIDENCE / 02', 1500, 49, 28, colors.muted, false, 356);
rect(64, 72, 1792, 2, colors.line);
text('Two models returned knee and leg coordinates.', 64, 140, 65, colors.text, true, 1792);
text('16 ran all 10 photos · 3 unsupported · 3 not run · 0 trial errors', 64, 193, 33, colors.muted, false, 1792);
text('Joint evidence first. Only pose outputs are ranked; other types are grouped, then alphabetical.', 64, 235, 27, colors.muted, false, 1792);
rect(64, 259, 1792, 2, colors.line);
text('RANK', 64, 286, 21, colors.muted, true, 70);
text('MODEL / CATALOG ENTRY', 144, 286, 22, colors.muted, true, 440);
text('OUTPUT / STATUS', 600, 286, 22, colors.muted, true, 260);
text('KNEES / 10', 886, 286, 22, colors.muted, true, 175);
text('LEG CHAINS / 10', 1076, 286, 22, colors.muted, true, 200);
text('OBSERVATION / WHY IT DID NOT RUN', 1295, 286, 22, colors.muted, true, 565);

let y = 324;
let rowIndex = 0;
for (let groupIndex = 0; groupIndex < groups.length; groupIndex++) {
  if (groupIndex) { rect(64, y - 20, 1792, 1, colors.line); y += 8; }
  for (const row of groups[groupIndex]) {
    const tint = row.ranked ? colors.green : row.status ? colors.amber : colors.muted;
    const rank = row.ranked ? String(rowIndex + 1).padStart(2, '0') : '—';
    parts.push(`<g data-model-id="${row.id}" data-rank="${row.ranked ? rowIndex + 1 : 'unranked'}" data-status="${row.status || 'ok'}">`);
    if (row.ranked) rect(64, y - 25, 1792, 30, '142C2A', 3);
    else if (row.status) rect(64, y - 25, 1792, 30, '282318', 3);
    text(rank, 76, y, 24, tint, row.ranked, 60);
    text(row.name, 144, y, 25, colors.text, row.ranked, 450);
    text(row.output, 600, y, 25, tint, false, 260);
    for (const [feature, x] of [['knees', 886], ['legs', 1076]]) {
      if (row.ranked) {
        const count = observations(row.id, feature);
        rect(x, y - 15, 104, 12, colors.track, 3);
        rect(x, y - 15, 104 * count / data.images.length, 12, colors.green, 3);
        text(`${count}/10`, x + 116, y, 24, colors.green, true, 68);
      } else text('—', x + 65, y, 24, colors.muted, false, 100);
    }
    text(row.reason, 1295, y, 24, row.status ? colors.amber : colors.muted, false, 560);
    parts.push('</g>');
    rowIndex++;
    y += 30;
  }
}
rect(64, 1003, 1792, 2, colors.line);
text('Coverage ≠ accuracy. “—” = no joint measurement, not zero detections.', 64, 1034, 26, colors.muted, false, 1300);
text('RAM guards are estimates, not crashes. CPU still images; no NPU or clinical validation.', 64, 1068, 24, colors.muted, false, 1330);
const target = pathToFileURL(path.join(out, 'index.html')).href;
parts.push('<a href="index.html" target="_blank" rel="noopener" tabindex="0" aria-label="View full benchmark report">');
parts.push('<rect x="1430" y="1019" width="426" height="51" rx="8" fill="#73D9A3"/>');
parts.push('<text x="1451" y="1054" font-size="32" font-weight="700" fill="#0B111B">View full benchmark ↗</text></a>');
slides.forEach(slide => {
  slide.addShape(standalone.ShapeType.roundRect, { x: unit(1430), y: unit(1019), w: unit(426), h: unit(51), radius: .07,
    fill: { color: colors.green }, line: { transparency: 100 }, hyperlink: { url: target } });
  slide.addText('View full benchmark ↗', { x: unit(1451), y: unit(1025), w: unit(390), h: unit(42), fontSize: 19.2,
    color: colors.bg, fontFace: 'Aptos', margin: 0, bold: true, hyperlink: { url: target } });
});
const notes = `The user selected joint-tracking evidence as the ranking criterion. Every one of the 22 catalog entries appears once. Only the two pose models have comparable knee and hip-knee-ankle chain outputs: rank by the number of images with an emitted leg chain, then by knee coverage. MediaPipe Pose Full has knees 8/10 and leg chains 7/10; PoseNet MobileNet has 4/10 and 3/10. Thresholds and runtimes differ. These fractions are output coverage, not accuracy. Other output categories are grouped for review and alphabetized inside each group; their order is not a performance ranking. Dashes mean no measured joint output, never a measured zero or a failed inference. Spatial specialists return face or hand outputs; semantic models return presence answers or scores; classifiers return image labels and DeepLabV3 returns a person mask. SmolVLM and Vision-Jev each returned 40 yes answers; that is not correctness and includes positives for legs on cropped/covered photographs. All 16 executed models completed ten images, giving 160 successful calls and zero retained trial errors. Three entries were unsupported and three not run; their 60 dispositions do not represent crashes. HSEmotion requires a face crop and predicts emotion; both Laya text checkpoints have no image encoder; the proposed MediaPipe-landmark classifier has no trained checkpoint. SelfJev FP32's guard estimated 23.09 GiB required against 13.72 GiB free; Clef Flash BF16's estimated 23.30 GiB against 13.70 GiB free. These are conservative preflight RAM estimates, not measured peak memory. No production model selection or clinical validation is established. Source: results.json and README.md beside the slide. The PowerPoint button targets the existing report on this machine. Retarget it when moving to a different machine. The HTML link is relative.`;
slides.forEach(slide => slide.addNotes(notes));
const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080" role="img" aria-labelledby="ranking-title ranking-desc" style="font-family:system-ui,sans-serif"><title id="ranking-title">All 22 catalog entries ordered by joint-tracking evidence.</title><desc id="ranking-desc">MediaPipe Pose Full ranks first and PoseNet second for emitted knee and leg-chain coverage. Fourteen other completed models are grouped by output type without a numeric rank. Three unsupported and three unrun entries have individual reasons. Coverage is not accuracy; no retained trial errors.</desc><rect width="1920" height="1080" fill="#${colors.bg}"/>${parts.join('\n')}</svg>`;
const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>All-model evidence ranking · SecondHands</title><style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;background:#05090f}body{display:grid;place-items:center}#ranking-slide{position:relative;width:100%;height:100%;max-width:177.777778vh;max-height:56.25vw;aspect-ratio:16/9}svg{display:block;width:100%;height:100%}a{cursor:pointer}a:hover rect,a:focus-visible rect{fill:#a4f0c6}a:focus-visible{outline:4px solid white;outline-offset:5px}@media print{@page{size:16in 9in;margin:0}html,body{width:16in;height:9in;background:#0b111b}#ranking-slide{max-width:none;max-height:none;width:100%;height:100%}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}</style></head><body><script type="application/hyperframes-slideshow+json">${JSON.stringify({ slides: [{ sceneId: 'ranking-slide', notes }], slideSequences: [] })}</script><div id="ranking-slide" data-composition-id="ranking-slide" data-no-timeline data-label="All-model evidence ranking" data-start="0" data-duration="1" data-width="1920" data-height="1080">${svg}</div></body></html>`;
async function main() {
  fs.writeFileSync(path.join(out, 'model-ranking-slide.html'), html);
  await standalone.writeFile({ fileName: path.join(out, 'model-ranking-slide.pptx') });
  await deck.writeFile({ fileName: path.join(out, 'benchmark-pitch-deck.pptx') });
  console.log(JSON.stringify({ rows: rows.length, ranked: groups[0].map(row => row.id), unsupported: rows.filter(row => row.status === 'unsupported').length,
    notRun: rows.filter(row => row.status === 'not_run').length, outputs: ['model-ranking-slide.html', 'model-ranking-slide.pptx', 'benchmark-pitch-deck.pptx'] }, null, 2));
}
main().catch(error => { console.error(error); process.exitCode = 1; });
