const {chromium}=require(process.env.SH_PLAYWRIGHT || 'playwright');
(async()=>{
  const browser=await chromium.launch({headless:true,channel:'msedge'});
  const page=await browser.newPage({viewport:{width:1512,height:1100},deviceScaleFactor:1});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://127.0.0.1:4317/5xsts/clinician.html');
  await page.screenshot({path:'output/5xsts-review/clinician-desktop.png',fullPage:true});
  console.log(JSON.stringify({title:await page.title(),errors,overflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth)}));
  await browser.close();
})().catch(e=>{console.error(e.message);process.exitCode=1;});
