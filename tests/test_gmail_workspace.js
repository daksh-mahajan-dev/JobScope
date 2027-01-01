const fs=require("node:fs"), path=require("node:path"), vm=require("node:vm"),assert=require("node:assert/strict");
const source=fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8");
const html=fs.readFileSync(path.join(__dirname,"../static/index.html"),"utf8");
const core=source.slice(source.indexOf("// Gmail consent"),source.indexOf("const SAMPLE ="));
const ids=[...html.matchAll(/id="([^"]+)"/g)].map(x=>x[1]);
function el(tag,text="",cls=""){return {tag,textContent:text,className:cls,children:[],hidden:false,append(...args){this.children.push(...args)},replaceChildren(){this.children=[]},addEventListener(){}};}
const elements=Object.fromEntries(ids.map(id=>[id,el("div")]));
let enabled=false,checked=false,requests=[],refreshes=0,confirmAnswer=true;
const entry={message_id:"a123",job_id:1,company:"RBC",title:"Developer Intern",status:"Received",previous_status:"Applied",subject:"Application receipt",received_at:"2026-12-30T20:30:00Z",evidence:"We received your application."};
const state=()=>({enabled,last_checked:checked?"2026-12-30T20:31:00Z":null,updates:checked?[entry]:[],suggestions:[],review:[],scanned:checked?1:0});
const sandbox={
  $:id=>elements[id],node:el,Date,document:{},window:{},setInterval(){},encodeURIComponent,
  request:async(url,opts)=>{
    requests.push({url,opts});
    if(url==="/api/gmail/status")return {connected:true,dependencies_installed:true,configured:true};
    if(url==="/api/gmail/automation"&&opts){enabled=JSON.parse(opts.body).enabled;return state();}
    if(url==="/api/gmail/automation")return state();
    if(url==="/api/gmail/scan"){checked=true;return {automation:state()};}
    throw Error(url);
  },
  confirm:()=>confirmAnswer,refresh:async()=>{refreshes++},showToast(){},
};
vm.createContext(sandbox);vm.runInContext(core,sandbox);
const run=expr=>vm.runInContext(expr,sandbox);
(async()=>{
  assert(!html.includes('data-view="inbox"'));
  assert(!html.includes('data-view="dashboard"'));
  assert(html.includes('id="tracker" class="view"'));
  await run("refreshGmailStatus()");
  assert.equal(elements["gmail-auto"].checked,false);
  assert.equal(elements["gmail-scan"].disabled,false);
  assert.equal(elements["gmail-review-details"].hidden,true);
  elements["gmail-auto"].checked=true;confirmAnswer=false;
  await run("toggleGmailAuto()");
  assert.equal(enabled,false);assert.equal(elements["gmail-auto"].checked,false);
  confirmAnswer=true;elements["gmail-auto"].checked=true;
  await run("toggleGmailAuto()");
  assert.equal(enabled,true);assert.equal(elements["gmail-auto"].checked,true);
  assert(requests.some(r=>r.url==="/api/gmail/automation"&&r.opts&&JSON.parse(r.opts.body).confirmed===true));
  await run("scanGmail()");
  assert.equal(refreshes,1);
  assert.equal(elements["gmail-updates-details"].hidden,false);
  assert.equal(elements["gmail-updates"].children.length,1);
  assert.match(elements["gmail-status"].textContent,/Auto-sync on/);
  assert.match(elements["gmail-updates-label"].textContent,/Recent automatic updates/);
  console.log("PASS: single workspace, opt-in automation, sync now, visible automatic history.");
})().catch(e=>{console.error(e);process.exitCode=1;});
