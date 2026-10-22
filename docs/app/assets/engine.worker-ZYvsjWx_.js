(function(){let e=`https://cdn.jsdelivr.net/pyodide/v0.27.7/full/`,t=null,n=null,r=null,i=e=>postMessage({status:e});function a(e){return new Promise(n=>t.FS.syncfs(e,()=>n()))}let o=null;function s(){o||=setTimeout(()=>{o=null,a(!1)},500)}async function c(r){i(`Loading the analysis engine (Python in your browser, first time about 15 MB)…`);let{loadPyodide:o}=await import(
/* @vite-ignore */
`${e}pyodide.mjs`);t=await o({indexURL:e});let[s]=await Promise.all([fetch(r).then(e=>{if(!e.ok)throw Error(`engine archive ${e.status}`);return e.arrayBuffer()}),t.loadPackage([`numpy`,`sqlite3`])]);t.unpackArchive(s,`zip`,{extractDir:`/engine`}),t.FS.mkdirTree(`/data`),t.FS.mount(t.FS.filesystems.IDBFS,{},`/data`),await a(!0),t.runPython(`
import json, sys
sys.path.insert(0, "/engine")
from secondhands.browser.service import BrowserService
_service = BrowserService("/data", classifier_weights="/engine/models/phase_mlp/phase_mlp_weights.npz")

def _call(op, payload):
    args = json.loads(payload)
    if op == "command":
        value = _service.command(args["message"], args.get("context"))
    elif op == "frame":
        value = _service.frame(args["landmarks"], args["capturedMs"], args["imageSize"], args["inferenceMs"])
    else:
        value = _service.request(args["method"], args["path"], args.get("query") or {}, args.get("body"))
    return json.dumps(value)
`),n=t.globals.get(`_call`),i(``)}self.onmessage=async e=>{let{id:t,op:a,args:o}=e.data;try{if(a===`init`){r??=c(o.engineUrl),r.catch(()=>{r=null}),await r,postMessage({id:t,ok:!0,value:null});return}if(!r)throw Error(`Engine not loaded`);await r;let e=JSON.parse(n(a,JSON.stringify(o)));postMessage({id:t,ok:!0,value:e}),(a===`command`?o.message.type!==`ping`:a===`request`&&o.method!==`GET`)&&s()}catch(e){i(``),postMessage({id:t,ok:!1,error:e instanceof Error?e.message:String(e)})}}})();