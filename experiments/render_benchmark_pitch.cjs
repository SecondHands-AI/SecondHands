/** Build the one-slide benchmark summary from the retained results, without inference.
 * npm install --prefix artifacts/benchmark-slide-tools pptxgenjs@4.0.1
 * node experiments/render_benchmark_pitch.cjs
 */
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const root = path.resolve(__dirname, '..');
const modules = path.join(root, 'artifacts/benchmark-slide-tools/node_modules');
const pptxgen = require(path.join(modules, 'pptxgenjs'));
const out = path.join(root, 'Wiki/model-benchmark');
const data = JSON.parse(fs.readFileSync(path.join(out, 'results.json'), 'utf8'));
const counts = id => Object.fromEntries(['knees', 'legs'].map(part => [part,
  data.results.filter(r => r.model_id === id && r.status === 'ok' && r.features[part].count > 0).length]));
const mp = counts('mediapipe-pose-estimation');
const pn = counts('posenet-mobilenet');
const total = data.images.length;
const completedModels = new Set(data.results.filter(r => r.status === 'ok').map(r => r.model_id)).size;
if (data.models.length !== 22 || total !== 10 || data.summary.dispositions.ok !== 160 ||
    mp.knees !== 8 || mp.legs !== 7 || pn.knees !== 4 || pn.legs !== 3) {
  throw new Error('Benchmark evidence changed. Review the slide narrative before regenerating.');
}

const color = { bg: '0B111B', panel: '111D2B', line: '2A3A4F', text: 'E8EDF5', muted: 'ACBBD0', green: '73D9A3', blue: '8FC7FF', track: '263548' };
const pptx = new pptxgen();
pptx.defineLayout({ name: 'PITCH', width: 16, height: 9 });
pptx.layout = 'PITCH';
pptx.author = 'SecondHands';
pptx.subject = 'Exploratory seated-image model benchmark';
pptx.title = 'Model choice changes what we can measure';
pptx.company = 'SecondHands';
pptx.lang = 'en-US';
pptx.theme = { headFontFace: 'Aptos Display', bodyFontFace: 'Aptos', lang: 'en-US' };
const slide = pptx.addSlide();
slide.background = { color: color.bg };
const parts = [];
const escape = value => String(value).replace(/[&<>\"]/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[char]));
const unit = px => px / 120;
function rect(x, y, w, h, fill, radius = 0) {
  parts.push(`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${radius}" fill="#${fill}"/>`);
  slide.addShape(radius ? pptx.ShapeType.roundRect : pptx.ShapeType.rect, {
    x: unit(x), y: unit(y), w: unit(w), h: unit(h), rectRadius: unit(radius),
    fill: { color: fill }, line: { color: fill, transparency: 100 }, radius: unit(radius)
  });
}
function text(value, x, y, size, fill = color.text, weight = 400, width = 1700) {
  parts.push(`<text x="${x}" y="${y}" font-size="${size}" font-weight="${weight}" fill="#${fill}">${escape(value)}</text>`);
  slide.addText(value, { x: unit(x), y: unit(y - size * .89), w: unit(width), h: unit(size * 1.25),
    fontSize: size * .6, color: fill, bold: weight >= 600, fontFace: 'Aptos',
    margin: 0, breakLine: false, valign: 'mid', paraSpaceAfterPt: 0 });
}
function bars(label, y, a, b) {
  text(label, 96, y, 42, color.text, 600, 1010);
  const barX = 96, barW = 880, barH = 25;
  [a, b].forEach((n, i) => {
    const barY = y + 24 + i * 47;
    rect(barX, barY, barW, barH, color.track, 6);
    rect(barX, barY, barW * n / total, barH, i ? color.blue : color.green, 6);
    text(`${n}/${total}`, 1008, barY + 27, 42, i ? color.blue : color.green, 700, 130);
  });
}

text('SECONDHANDS', 96, 79, 32, color.text, 700, 440);
text('MODEL BENCHMARK', 1383, 79, 32, color.muted, 500, 441);
rect(96, 111, 1728, 2, color.line);
text('Model choice changes', 96, 222, 94, color.text, 700, 1710);
text('what we can measure.', 96, 326, 94, color.text, 700, 1710);

[[String(data.models.length), 'catalog entries', 96, 218], [String(total), 'fixed images', 674, 805],
 [String(data.summary.dispositions.ok), 'successful image calls', 1192, 1370]].forEach(([n, label, x, labelX]) => {
  text(n, x, 443, 76, color.text, 700, 175);
  text(label, labelX, 432, 40, color.muted, 400, 455);
});
rect(96, 483, 1728, 2, color.line);

text('Images with qualifying output', 96, 553, 42, color.text, 600, 1090);
rect(96, 582, 18, 18, color.green, 4);
text('MediaPipe Pose Full', 131, 604, 40, color.muted, 400, 510);
rect(660, 582, 18, 18, color.blue, 4);
text('PoseNet MobileNet', 695, 604, 40, color.muted, 400, 430);
bars('Knee landmark', 671, mp.knees, pn.knees);
bars('Hip–knee–ankle leg chain', 826, mp.legs, pn.legs);

rect(1216, 527, 608, 399, color.panel, 20);
rect(1216, 548, 5, 75, color.green);
text('THE TAKEAWAY', 1260, 584, 30, color.green, 700, 520);
text('A “yes” is not', 1260, 658, 56, color.text, 700, 520);
text('a joint location.', 1260, 722, 56, color.text, 700, 520);
text('Pose models return', 1260, 795, 40, color.muted, 400, 535);
text('joint coordinates.', 1260, 846, 40, color.muted, 400, 535);
text('Yes/no answers do not.', 1260, 893, 40, color.muted, 400, 535);

rect(96, 971, 1728, 2, color.line);
text('Coverage ≠ accuracy.', 96, 1013, 40, color.muted, 600, 1210);
text('CPU still images; no NPU or clinical validation.', 96, 1056, 36, color.muted, 400, 1210);
parts.push('<a href="index.html" target="_blank" rel="noopener" tabindex="0" aria-label="View full benchmark report">');
parts.push('<rect x="1354" y="987" width="470" height="61" rx="9" fill="#73D9A3"/>');
parts.push('<text x="1382" y="1028" font-size="35" font-weight="700" fill="#0B111B">View full benchmark ↗</text></a>');
const reportURL = pathToFileURL(path.join(out, 'index.html')).href;
slide.addShape(pptx.ShapeType.roundRect, { x: unit(1354), y: unit(987), w: unit(470), h: unit(61), radius: .07,
  fill: { color: color.green }, line: { transparency: 100 },
  hyperlink: { url: reportURL, tooltip: 'Open the full benchmark report in this checkout' } });
slide.addText('View full benchmark ↗', { x: unit(1382), y: unit(995), w: unit(418), h: unit(48),
  fontSize: 21, fontFace: 'Aptos', bold: true, color: color.bg, margin: 0,
  hyperlink: { url: reportURL, tooltip: 'Open the full benchmark report in this checkout' } });

const notes = `This exploratory benchmark assessed ${data.models.length} catalog entries on ${total} fixed public chair photographs. ${completedModels} runners completed all ten images, producing 160 successful image calls, 30 unsupported combinations and 30 not-run combinations, with zero trial errors in retained records. The catalog includes one proposed untrained classifier. The chart counts images with at least one qualifying knee or same-side hip–knee–ankle chain under each adapter's rules; it does not score accuracy. MediaPipe Pose Full emitted knee observations on 8/10 and leg chains on 7/10; PoseNet MobileNet emitted 4/10 and 3/10. Thresholds and runtime profiles differ. MediaPipe ran under x64 emulation; PoseNet used native ARM64 PyTorch, on a Snapdragon X Elite. No sustained frame rate, NPU performance or clinical accuracy was measured in this comparison. Semantic presence answers do not include joint coordinates. This slide does not select a production model. Source: results.json and README.md alongside this slide. The PowerPoint button targets the existing report's absolute file URL in the checkout where this slide was generated, so copying this slide into another deck on this machine preserves its target. Retarget it when moving to another machine. The HTML version uses a relative link to index.html.`;
slide.addNotes(notes);

const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1920 1080" role="img" aria-labelledby="slide-title slide-desc" style="font-family:system-ui,sans-serif"><title id="slide-title">Model choice changes what we can measure.</title><desc id="slide-desc">22 catalog entries, 10 fixed images, 160 successful image calls. MediaPipe Pose Full emitted knees on 8 of 10 images and leg chains on 7 of 10. PoseNet MobileNet emitted knees on 4 of 10 and leg chains on 3 of 10. Coverage is not accuracy. CPU still images; no NPU or clinical validation.</desc><rect width="1920" height="1080" fill="#${color.bg}"/>${parts.join('\n')}</svg>`;
const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Model benchmark · SecondHands pitch slide</title>
<style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;background:#05090f}body{display:grid;place-items:center}#benchmark-pitch{position:relative;width:100%;height:100%;max-width:177.777778vh;max-height:56.25vw;aspect-ratio:16/9}svg{display:block;width:100%;height:100%}a{cursor:pointer}a:hover rect,a:focus-visible rect{fill:#a4f0c6}a:focus-visible{outline:4px solid white;outline-offset:5px}@media print{@page{size:16in 9in;margin:0}html,body{width:16in;height:9in;background:#0b111b}#benchmark-pitch{max-width:none;max-height:none;width:100%;height:100%}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}</style>
</head><body>
<script type="application/hyperframes-slideshow+json">${JSON.stringify({ slides: [{ sceneId: 'benchmark-pitch', notes }], slideSequences: [] })}</script>
<div id="benchmark-pitch" data-composition-id="benchmark-pitch" data-no-timeline data-label="Model benchmark" data-start="0" data-duration="1" data-width="1920" data-height="1080">${svg}</div>
</body></html>`;
async function main() {
  fs.writeFileSync(path.join(out, 'pitch-slide.html'), html);
  await pptx.writeFile({ fileName: path.join(out, 'pitch-slide.pptx') });
  console.log(JSON.stringify({ html: 'Wiki/model-benchmark/pitch-slide.html', pptx: 'Wiki/model-benchmark/pitch-slide.pptx',
    source: pathToFileURL(path.join(out, 'index.html')).href, catalogEntries: data.models.length,
    images: total, successfulCalls: data.summary.dispositions.ok, completedModels, coverage: { mediapipe: mp, posenet: pn } }, null, 2));
}
module.exports = { pptx, html };
if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });
