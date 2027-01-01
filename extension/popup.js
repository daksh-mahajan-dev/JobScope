"use strict";
const BASE="http://127.0.0.1:8000";
const $=id=>document.getElementById(id);
let capture=null,draft=null,analysis=null,existing=null,baseline=null,tabId=null,busy=false;
const fields=["company","title","location","deadline","work_term","status","notes"];
function message(text,type=""){ $("message").textContent=text;$("message").className="message "+type; }
function snapshot(){return JSON.stringify(job());}
function buttonState(){
  const saved=!!existing && baseline===snapshot();
  $("import").disabled=busy||saved;
  $("import").textContent=busy?"Working…":saved?"✓ In your tracker":existing?"Save changes":"Add to tracker";
  $("import").className="primary"+(saved?" saved":"");
  $("full").disabled=busy;
  $("full").textContent=existing?"View in dashboard ↗":"Full analysis ↗";
  $("retry").disabled=busy;
}
function setBusy(value){busy=value;for(const field of fields)$(field).disabled=value;buttonState();}
async function badge(saved){
  if(tabId===null)return;
  try{
    await chrome.action.setBadgeBackgroundColor({tabId,color:"#245e4c"});
    await chrome.action.setBadgeText({tabId,text:saved?"✓":""});
  }catch(_){/* visual acknowledgement remains in the popup */}
}
async function request(path,body,method){
  let response;
  try{
    response=await fetch(BASE+path,{method:method||(body===undefined?"GET":"POST"),...(body===undefined?{}:{headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}),signal:AbortSignal.timeout(12000)});
  }catch(_){throw new Error("Can't reach JobScope. Start the local server and try again.");}
  const payload=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(typeof payload.detail==="string"?payload.detail:"Check the fields and make sure you're running the latest JobScope.");
  return payload;
}
function safeToken(input){
  if(!/^[A-Za-z0-9_-]{20,80}$/.test(input||""))throw new Error("Invalid local draft. Try again.");
  return input;
}
function termText(t){return t?(t.approximate?"Approx. ":"")+(t.ranges?t.ranges.map(([a,b])=>a===b?String(a):a+"–"+b).join(" or "):t.options?t.options.join(" or "):t.max===null?t.min+"–"+t.typical_max+"+":t.min===t.max?t.min:t.min+"–"+t.max)+" months":"";}
function job(){
  const values=Object.fromEntries(fields.map(f=>[f,$(f).value.trim()]));
  return {...values,deadline:values.deadline||null,url:draft?.url||""};
}
function fill(record){for(const field of fields)$(field).value=record[field]??"";}
async function markSaved(record,updated=false){
  if(!record || !Number.isInteger(record.id) || record.id<=0)throw new Error("Save not confirmed. Reopen the popup to check your tracker.");
  existing=record;fill(record);baseline=snapshot();
  message(updated?"✓ Changes saved":"✓ Saved in Applications","ready");
  await badge(true);
}
async function load(){
  if(busy)return;
  capture=draft=analysis=existing=baseline=null;setBusy(true);
  $("retry").hidden=true;$("import-form").hidden=true;
  message("Reading posting…");
  try{
    const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
    if(!tab?.id || !/^https?:\/\//i.test(tab.url||""))throw new Error("Open a public job posting, then click JobScope again.");
    tabId=tab.id;
    await badge(false);
    let result;
    try{[result]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:captureJobPosting});}
    catch(_){throw new Error("Chrome won't let JobScope read this page. Try a public job description.");}
    capture=result?.result;
    if(!capture||capture.error)throw new Error(capture?.error||"Couldn't read this posting.");
    const {token}=await request("/api/extension-captures",capture);
    draft=await request("/api/extension-captures/"+safeToken(token));
    const found=await request("/api/extension-lookup",{url:draft.url});
    if(found.job){
      existing=found.job;fill(existing);baseline=snapshot();
      message("✓ Already in your tracker","ready");
      await badge(true);
    }else{
      analysis=await request("/api/analyze",{posting:draft.posting,use_ai:false});
      analysis.import_url=draft.url;analysis.import_source=draft.source;
      analysis.warnings=[...(analysis.warnings||[]),...(draft.warnings||[])];
      const values=Object.fromEntries(["company","title","location","deadline"].map(f=>[f,analysis[f]?.value||draft[f]||""]));
      fill({...values,work_term:termText(analysis.work_term?.value)||"4 months",status:"Saved",notes:""});
      message("Review and add.");
      await badge(false);
    }
    $("source").textContent=new URL(draft.url).hostname;
    $("import-form").hidden=false;
  }catch(error){message(error.message,"error");$("retry").hidden=false;}
  finally{setBusy(false);}
}
async function save(event){
  event.preventDefault();
  if(busy||!draft||(!existing&&!analysis))return;
  if(existing&&baseline===snapshot())return;
  const payload=job();
  for(const field of ["company","title"]){
    if(!payload[field]){
      message("Enter a "+(field==="title"?"role title":"company name")+" first.","error");
      $(field).focus();return;
    }
  }
  if(!$("deadline").validity.valid){$("details").open=true;message("Check the deadline date.","error");$("deadline").focus();return;}
  setBusy(true);$("import").textContent="Saving…";message("Saving…");
  const isUpdate=!!existing;
  try{
    const original=isUpdate?JSON.parse(baseline):null;
    const changes=isUpdate?Object.fromEntries(Object.entries(payload).filter(([key,value])=>value!==original[key])):payload;
    const record=isUpdate?await request("/api/jobs/"+existing.id,changes,"PATCH"):await request("/api/jobs",{...payload,analysis});
    await markSaved(record,isUpdate);
  }catch(error){message(error.message,"error");}
  finally{setBusy(false);}
}
async function openAnalysis(){
  if(busy||!capture||!draft)return;
  if(existing){await openDashboard();return;}
  setBusy(true);
  try{
    const {url,...draft_fields}=job();
    const {token}=await request("/api/extension-captures",{...capture,draft_fields});
    await chrome.tabs.create({url:BASE+"/?capture="+safeToken(token)+"#analyzer"});
  }catch(error){message(error.message,"error");}
  finally{setBusy(false);}
}
$("import-form").addEventListener("submit",save);
$("import-form").addEventListener("input",()=>{if(!busy&&existing){message(baseline===snapshot()?"✓ In your tracker":"Unsaved changes",baseline===snapshot()?"ready":"");buttonState();}});
$("retry").addEventListener("click",load);
$("full").addEventListener("click",openAnalysis);
const openDashboard=()=>chrome.tabs.create({url:BASE+"/#tracker"});
$("dashboard").addEventListener("click",openDashboard);
load();
