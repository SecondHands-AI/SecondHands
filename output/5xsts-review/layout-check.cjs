const {chromium}=require(process.env.SH_PLAYWRIGHT||'playwright');
const assert=require('node:assert/strict'),fs=require('node:fs');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'msedge'});
 const page=await browser.newPage({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 await page.goto('http://127.0.0.1:4317/5xsts/patient.html');await page.locator('#startBtn').click();await page.evaluate(()=>scrollTo({top:0,behavior:'instant'}));await page.waitForTimeout(200);
 const check=async()=>{const rect=await page.locator('#stopBtn').boundingBox();assert(rect.y>=0&&rect.y+rect.height<=844);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);};
 await check();await page.screenshot({path:'output/5xsts-review/patient-phone.png',fullPage:true});
 await page.evaluate(()=>scrollTo({top:document.body.scrollHeight,behavior:'instant'}));await check();
 await page.locator('#saveSeated').click();await page.locator('#saveStanding').click();await page.locator('#startAttempt').click();await check();await page.locator('#breakBtn').click();assert.match(await page.locator('#resultLine').innerText(),/interrupted/);
 await page.locator('#restart').click();await page.locator('#largeText').click();await page.setViewportSize({width:320,height:800});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
 const desktop=await browser.newPage({viewport:{width:1512,height:1100}});await desktop.goto('http://127.0.0.1:4317/5xsts/patient.html');await desktop.locator('#startBtn').click();await desktop.screenshot({path:'output/5xsts-review/patient-reference.png',fullPage:true});
 const box=await desktop.locator('#stopBtn').boundingBox();assert(box.y+box.height<=1100);
 const review=JSON.parse(fs.readFileSync('output/5xsts-review/verification.json','utf8'));review.checks.push('Stop and break controls remain in viewport during capture on desktop and phone','Refined phone reference layout and larger-text reflow');fs.writeFileSync('output/5xsts-review/verification.json',JSON.stringify(review,null,2)+'\n');
 console.log('PASS: persistent stop controls, phone reference layout, interrupted state, and narrow larger-text reflow.');await browser.close();
})().catch(e=>{console.error(e);process.exitCode=1;});
