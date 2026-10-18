const fs=require('fs'),path=require('path');
const roots=['docs/5xsts','output/images/5xsts-views-2026-10-17','output/5xsts-review'];
const textFiles=[];
function walk(dir){for(const item of fs.readdirSync(dir,{withFileTypes:true})){const f=path.join(dir,item.name);if(item.isDirectory())walk(f);else if(/\.(?:html|css|js|mjs|cjs|json|ps1|md)$/.test(f))textFiles.push(f);}}
roots.forEach(walk);
const failures=[];let localLinks=0;
const signature=[['personal home path',/[A-Z]:[\\/]Users[\\/][A-Za-z]/i],['API credential',/sk-[a-zA-Z0-9_-]{30,}/],['private conversation',/https:\/\/(?:chatgpt\.com\/c\/|claude\.ai\/chat\/)/]];
for(const f of textFiles){const body=fs.readFileSync(f,'utf8');for(const [name,pattern] of signature)if(pattern.test(body))failures.push(f+': '+name);if(/\.json$/.test(f))try{JSON.parse(body);}catch{failures.push(f+': invalid JSON');}}
for(const f of textFiles.filter(f=>/\.html$/.test(f))){const body=fs.readFileSync(f,'utf8');for(const match of body.matchAll(/(?:href|src)="([^"#]+)(?:#[^"]*)?"/g)){const href=match[1];if(/^(?:https?:|blob:|data:)/.test(href))continue;const file=path.resolve(path.dirname(f),decodeURIComponent(href.split('?')[0]));localLinks++;if(!fs.existsSync(file))failures.push(f+': missing '+href);}}
function anchors(f){return new Set([...fs.readFileSync(f,'utf8').matchAll(/^#{1,6}\s+(.+)$/gm)].map(m=>m[1].trim().toLowerCase().replace(/[^\p{L}\p{N}_\-\s]/gu,'').replace(/\s/g,'-')));}
const wikiFiles=['Wiki/design/5xsts-camera-assessment.md','Wiki/index.md','Wiki/plan.md','Wiki/log.md'];
for(const f of wikiFiles){const body=fs.readFileSync(f,'utf8');const lines=f.endsWith('5xsts-camera-assessment.md')?body.split(/\r?\n/):body.split(/\r?\n/).filter(l=>/5xsts|SH-S-034|SH-T-076/.test(l));for(const line of lines){if(/[ \t]+$/.test(line))failures.push(f+': trailing whitespace');for(const m of line.matchAll(/\[[^\]]+\]\(([^)]+)\)/g)){if(/^(?:https?:|mailto:)/.test(m[1]))continue;const [dest,hash]=m[1].split('#');const file=dest?path.resolve(path.dirname(f),decodeURIComponent(dest)):path.resolve(f);localLinks++;if(!fs.existsSync(file))failures.push(f+': missing '+m[1]);else if(hash&&file.endsWith('.md')&&!anchors(file).has(hash))failures.push(f+': missing heading '+m[1]);}}}
const review=JSON.parse(fs.readFileSync('output/5xsts-review/verification.json','utf8'));
if(review.status!=='passed'||review.checks.length!==25)failures.push('Browser verification not complete');
const source=fs.readFileSync('Wiki/index.md','utf8');if(!/\| SH-S-033 [^\r\n]+\r?\n\| SH-S-034 /.test(source))failures.push('Source record table discontinuity');
if(failures.length){console.error(failures.join('\n'));process.exitCode=1;}else{review.fileChecks={textFiles:textFiles.length,localLinks,credentialAndPrivatePathPatterns:'none detected',markdownLinks:'passed',json:'passed'};fs.writeFileSync('output/5xsts-review/verification.json',JSON.stringify(review,null,2)+'\n');console.log(`PASS: ${textFiles.length} text files, ${localLinks} local links and headings, JSON receipts, private-path and credential patterns, and source table.`);}
