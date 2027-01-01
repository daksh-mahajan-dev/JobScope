"use strict";
const $ = (id) => document.getElementById(id);
const STATUS = ["Saved", "Applied", "Received", "Interview", "Offer", "Rejected", "Withdrawn"];
let calendarView=null;
let jobs = [], lastAnalysis = null, lastImport = null, editingId = null, editingOriginal = null, toastTimer = null;

function node(tag, text = "", cls = "") {
  const el = document.createElement(tag);
  if (text !== "") el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function showToast(message, error = false) {
  clearTimeout(toastTimer);
  $("toast").textContent = message;
  $("toast").className = error ? "toast error" : "toast";
  $("toast").hidden = false;
  toastTimer = setTimeout(() => $("toast").hidden = true, 6000);
}
async function request(url, options = {}) {
  const response = await fetch(url, { ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : Array.isArray(body.detail) ? body.detail.map(d => d.msg).join("; ") : "Request failed.";
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
}
function showView(view) {
  if(view==="dashboard"||view==="inbox")view="tracker";
  document.querySelectorAll(".view").forEach(el => el.hidden = el.id !== view);
  document.querySelectorAll(".nav-item").forEach(el => {const active=el.dataset.view===view;el.classList.toggle("active",active);if(active)el.setAttribute("aria-current","page");else el.removeAttribute("aria-current");});
  $("view-title").textContent = { analyzer: "Preflight", tracker: "Applications" }[view];
  if(location.hash!=="#"+view) history.replaceState(null,"","#"+view);
  window.scrollTo({ top: 0, behavior: "auto" });

}
function empty(message, detail) {
  const box = node("div", "", "empty");
  box.append(node("div", "◎", "empty-icon"), node("h4", message), node("p", detail));
  return box;
}
function displayDate(value) {
  if (!value) return "Not stated";
  const parsed = new Date(value + "T12:00:00");
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}
function card(job, deadline = false) {
  const row = node("div", "", "card-row");
  const mark = node("div", job.company.slice(0,2).toUpperCase(), "company-mark");
  const info = node("div", "", "card-body");
  info.append(node("strong", job.title), node("small", job.company + (job.location ? " · " + job.location : "")));
  const right = deadline ? node("span", displayDate(job.deadline), "date") : node("span", job.status, "pill " + job.status);
  row.append(mark, info, right);
  return row;
}
async function refresh() {
  try {
    const [records, stats] = await Promise.all([request("/api/jobs"), request("/api/stats")]);
    jobs = records;
    $("total").textContent = stats.total;
    $("applied").textContent = (stats.counts.Applied||0)+(stats.counts.Received||0);
    $("interviews").textContent = stats.counts.Interview + stats.counts.Offer;
    $("due").textContent = stats.upcoming.length;
    $("nav-count").textContent = stats.total;
    if(calendarView)calendarView.update(jobs);
    else calendarView=JobScopeCalendar.render($("calendar-panel"),jobs,{onEdit:job=>openSchedule(job.id)});
    const pipe = $("pipeline"); pipe.replaceChildren();
    STATUS.forEach(status => {
      const row = node("div", "", "pipeline-row");
      const label = node("div", "", "bar-label"); label.append(node("span", status), node("span", String(stats.counts[status]||0)));
      const track = node("div", "", "bar-track"); const bar = node("div", "", "bar "+status);
      bar.style.width = (stats.total ? (stats.counts[status]||0) / stats.total * 100 : 0) + "%";
      track.append(bar); row.append(label, track); pipe.append(row);
    });
    renderTable();
  } catch (err) { showToast(err.message, true); }
}
function evidence(text) { return text ? node("blockquote", text, "evidence") : null; }
function addEvidence(parent, text) {
  const el=evidence(text);
  if(el){const detail=node("details","","evidence-disclosure");detail.append(node("summary","View source"),el);parent.append(detail);}
}
function termText(t) {return (t.approximate?"Approx. ":"")+(t.ranges?t.ranges.map(([a,b])=>a===b?String(a):a+"–"+b).join(" or "):t.options?t.options.join(" or "):t.max===null?t.min+"–"+t.typical_max+"+":t.min===t.max?t.min:t.min+"–"+t.max)+" months";}
function resultField(label, field, formatter = x => x) {
  const el = node("div", "", "result-field");
  el.append(node("small", label), node("strong", field?.value == null ? "Not extracted" : formatter(field.value)));
  addEvidence(el, field?.evidence);
  return el;
}
function renderResults(data) {
  const root=$("results"); root.className="";root.replaceChildren();
  $("mode").textContent = data.mode==="ai+rules" ? "AI + rules" : data.mode==="rules" ? "Local rules" : "Rules fallback";
  const summary = node("div","","result-summary");
  summary.append(resultField("Deadline",data.deadline,displayDate),
    resultField("Work term",data.work_term,termText));
  root.append(summary);
  if(data.import_url && /^https?:\/\//i.test(data.import_url)){
    const link=node("a","Open original posting ↗","text-btn");link.href=data.import_url;link.target="_blank";link.rel="noopener noreferrer";root.append(link);
  }
  for(const warning of data.warnings || []) root.append(node("div",warning,"warning"));
  root.append(node("h4","Eligibility checks","section-label"));
  for(const check of data.eligibility || []) {
    const item=node("div","","result-item"), line=node("div","","result-line");
    line.append(node("strong",check.label),node("span",check.status, "pill "+(check.status==="possible mismatch"?"mismatch":check.status==="matches"?"matches":"neutral")));
    item.append(line,node("p",check.detail)); addEvidence(item,check.evidence); root.append(item);
  }
  root.append(node("h4","Document checklist","section-label"));
  if(!data.documents?.length) root.append(node("p","None extracted; verify in the original posting.","fine-print"));
  for(const doc of data.documents || []) {
    const item=node("div","","result-item"), line=node("div","","result-line");
    line.append(node("strong",doc.name),node("span",doc.level,"pill neutral"));
    item.append(line);addEvidence(item,doc.evidence);root.append(item);
  }
  root.append(node("h4","Skills identified","section-label"));
  const skillList=node("div","","skill-list");
  for(const skill of data.skills || []) {
    const tag=node("span",skill.name+" · "+skill.level+(skill.level==="required" && skill.profile_match==="not listed"?" · review":""),"skill "+skill.level);
    tag.title=skill.evidence; skillList.append(tag);
  }
  root.append(skillList);
  if(data.skills?.length){
    const detail=node("details","","skills-disclosure");detail.append(node("summary","Review skill evidence"));
    data.skills.forEach(skill=>{const el=node("div","","result-item");el.append(node("strong",skill.name+" · "+skill.level));if(skill.profile_match)el.append(node("p",skill.profile_match==="listed"?"In your listed skills":"Not in your listed skills; verify your actual experience."));addEvidence(el,skill.evidence);detail.append(el);});
    root.append(detail);
  }
  if(data.ai_findings?.length){
    root.append(node("h4","AI findings • review each quote","section-label"));
    data.ai_findings.forEach(f=>{const el=node("div","","result-item");el.append(node("strong",f.category+" — "+f.value));addEvidence(el,f.evidence);root.append(el);});
    root.append(node("p","A matching quote proves it exists in the posting, not that the model interpreted it correctly.","fine-print"));
  }
}
function formJob(form) {
  const values=Object.fromEntries(new FormData(form).entries());
  for(const key of ["deadline","follow_up_date","interview_at"])if(key in values)values[key]=values[key]||null;
  return values;
}
function fillForm(form, record) {
  for(const [key,value] of Object.entries(record)){
    if(form.elements.namedItem(key)) form.elements.namedItem(key).value=value ?? "";
  }
}
// An extension capture is an uncommitted draft. It is analyzed locally, not auto-saved.
async function receiveCapture(){
  const token=new URLSearchParams(location.search).get("capture");
  if(!token)return;
  history.replaceState(null,"",location.pathname+"#analyzer");
  showView("analyzer");
  const info=$("import-info");
  if(!/^[A-Za-z0-9_-]{20,80}$/.test(token)){
    info.className="import-info failed";info.textContent="Invalid capture link. Click the extension again.";return;
  }
  info.className="import-info";info.textContent="Opening captured job…";
  try{
    const data=await request("/api/extension-captures/"+encodeURIComponent(token));
    lastImport=data;
    $("posting-url").value=data.url;
    $("posting").value=data.posting;
    $("posting").dispatchEvent(new Event("input"));
    $("use-ai").checked=false; // never incur AI charges merely from capturing a tab
    info.className="import-info success";info.textContent="Captured from Chrome. Review and save the posting.";
    await analyze();
    if(data.draft_fields && lastAnalysis) fillForm($("save-form"),data.draft_fields);
  }catch(err){
    info.className="import-info failed";info.textContent=err.message;
    $("posting-details").open=true;
    showToast(err.message,true);
  }
}
async function importURL(){
  const url=$("posting-url").value.trim();
  if(!url){showToast("Paste the public job posting URL first.",true);return;}
  const btn=$("import-btn");btn.disabled=true;btn.textContent="Reading…";
  const info=$("import-info");info.className="import-info";info.textContent="Reading public page. This may take a few seconds…";
  lastImport=null;lastAnalysis=null;$("save-panel").hidden=true;
  try{
    const data=await request("/api/import-url",{method:"POST",body:JSON.stringify({url})});
    lastImport=data;
    $("posting-url").value=data.url;
    $("posting").value=data.posting;
    $("posting").dispatchEvent(new Event("input"));
    info.className="import-info success";
    info.textContent="Imported from "+data.source+". Review and correct the extracted details.";
    await analyze();
  }catch(err){
    info.className="import-info failed";info.textContent=err.message;
    if($("posting-details"))$("posting-details").open=true;
    showToast("Could not read the full posting. Paste its text instead.",true);
  }finally{btn.disabled=false;btn.textContent="Import & analyze";}
}
async function analyze() {
  const posting=$("posting").value.trim();
  if(posting.length<20){showToast("Paste at least a few lines of the posting.",true);return;}
  const btn=$("analyze-btn");btn.disabled=true;btn.textContent="Analyzing…";
  $("save-panel").hidden=true;lastAnalysis=null;$("mode").textContent="Working";
  $("results").replaceChildren(empty("Reading the posting", "Extracting evidence-backed requirements…"));
  try{
    const profile={year:Number($("year").value)||null,grad_year:Number($("grad").value)||null,months:Number($("months").value)||null,known_skills:$("known-skills").value.split(",").map(x=>x.trim()).filter(Boolean).slice(0,80)};
    const result=await request("/api/analyze",{method:"POST",body:JSON.stringify({posting,use_ai:$("use-ai").checked,profile})});
    if(lastImport){
      result.import_source=lastImport.source;
      result.import_url=lastImport.url;
      result.warnings.push(...(lastImport.warnings||[]));
    }
    lastAnalysis=result;renderResults(result);
    const form=$("save-form");form.reset();
    const t=result.work_term.value;
    fillForm(form,{company:result.company.value||"",title:result.title.value||"",location:result.location.value||"",deadline:result.deadline.value||"",work_term:t?termText(t):"4 months",url:lastImport?.url||$("posting-url").value.trim()});
    $("save-panel").hidden=false;
    if($("posting-details"))$("posting-details").open=false;
    if($("profile-details"))$("profile-details").open=false;
    showToast("Analysis complete. Review the evidence and save the job.");
  }catch(err){$("results").replaceChildren(empty("Analysis failed",err.message));$("mode").textContent="Error";showToast(err.message,true);}
  finally{btn.disabled=false;btn.textContent="Analyze pasted text";}
}
async function saveNew(event) {
  event.preventDefault();
  const payload=formJob(event.currentTarget);
  payload.analysis=lastAnalysis || {};
  try {
    await request("/api/jobs",{method:"POST",body:JSON.stringify(payload)});
    showToast("Opportunity saved.");$("save-form").reset();$("save-panel").hidden=true;lastAnalysis=null;
    await refresh();showView("tracker");
  } catch(err){showToast(err.message,true);}
}
function renderTable() {
  const area=$("job-table");area.replaceChildren();
  const search=$("job-search").value.trim().toLowerCase(),status=$("status-filter").value;
  const filtered=jobs.filter(job=>(!status||job.status===status)&&(!search||[job.company,job.title,job.location].join(" ").toLowerCase().includes(search)));
  $("tracker-caption").textContent=filtered.length+" of "+jobs.length+" opportunities";
  if(!filtered.length){area.append(empty("No matching opportunities",jobs.length?"Try different search or status filters.":"Save an analyzed posting or add one manually."));return;}
  const wrap=node("div","","table-wrap"),table=node("table"),thead=node("thead"),head=node("tr");
  ["Company / role","Next action","Work term","Status","Actions"].forEach(h=>head.append(node("th",h)));
  thead.append(head);table.append(thead);
  // Active interview/offer decisions first, then roles to apply for, then submitted and closed roles.
  const order=["Interview","Offer","Saved","Applied","Received","Rejected","Withdrawn"];
  const groupNames={Interview:"Interviews",Offer:"Offers",Saved:"Saved opportunities",Applied:"Applied",Received:"Application received",Rejected:"Rejected",Withdrawn:"Withdrawn"};
  for(const groupStatus of order){
    const members=filtered.filter(job=>job.status===groupStatus);
    if(!members.length)continue;
    const body=node("tbody","","application-group");body.dataset.status=groupStatus;
    const groupRow=node("tr","","group-heading"),groupCell=node("th","","group-label");
    groupCell.colSpan=5;groupCell.scope="rowgroup";
    const heading=node("span","","group-title");
    heading.append(node("span","","group-dot"),node("span",groupNames[groupStatus]),node("span",String(members.length),"group-count"));
    groupCell.append(heading);groupRow.append(groupCell);body.append(groupRow);
    members.forEach(job=>{
    const row=node("tr"),name=node("td");
    name.append(node("strong",job.title),node("small",job.company+(job.location?" · "+job.location:"")));
    if(job.url && /^https?:\/\//i.test(job.url)){const a=node("a"," ↗");a.href=job.url;a.target="_blank";a.rel="noopener noreferrer";name.append(a);}
    if(job.requisition_id)name.append(node("small","Req "+job.requisition_id,"req-id"));
    const task=node("td");
    const next=JobScopeCalendar.upcomingActions([job],JobScopeCalendar.dayKey(new Date()))[0];
    if(next){
      const b=node("button",next.caption,"next-action-btn");b.addEventListener("click",()=>openSchedule(job.id));task.append(b,node("small",next.date?displayDate(next.date):"No date set"));
    }else{task.append(node("small","—"));}
    row.append(name,task,node("td",job.work_term||"—"));
    const statusCell=node("td"),select=node("select","","status-select");select.dataset.status=job.status;select.setAttribute("aria-label","Status for "+job.title);
    STATUS.forEach(s=>{const option=node("option",s);option.selected=s===job.status;select.append(option);});
    select.addEventListener("change",async()=>{try{await request("/api/jobs/"+job.id,{method:"PATCH",body:JSON.stringify({status:select.value})});await refresh();showToast("Status updated.");}catch(err){showToast(err.message,true);select.value=job.status;}});
    statusCell.append(select);row.append(statusCell);
    const actions=node("td");const edit=node("button","Edit");edit.addEventListener("click",()=>openEditor(job));
    const del=node("button","Delete","danger");del.addEventListener("click",async()=>{if(confirm("Delete "+job.title+" at "+job.company+"?")){try{await request("/api/jobs/"+job.id,{method:"DELETE"});await refresh();showToast("Opportunity deleted.");}catch(err){showToast(err.message,true);}}});
    actions.append(edit,del);row.append(actions);body.append(row);
    });
    table.append(body);
  }
  wrap.append(table);area.append(wrap);
}
function openEditor(job=null) {
  editingId=job?.id||null;editingOriginal=job;
  $("edit-form").reset();
  $("edit-dialog").querySelector("h3").textContent=job?"Edit opportunity":"Add opportunity";
  if(job) fillForm($("edit-form"),job);
  const evidenceBox=$("saved-evidence"); evidenceBox.replaceChildren();
  if(job?.analysis && Object.keys(job.analysis).length){
    const details=node("details");details.append(node("summary","Saved preflight evidence"));
    const data=job.analysis;
    for(const [label,field] of [["Deadline",data.deadline],["Work term",data.work_term]]){
      if(field?.evidence){const el=node("div","","result-item");el.append(node("strong",label));addEvidence(el,field.evidence);details.append(el);}
    }
    for(const item of [...(data.documents||[]),...(data.skills||[]),...(data.eligibility||[]),...(data.ai_findings||[])]){
      const el=node("div","","result-item");el.append(node("strong",(item.name||item.label||item.category)+(item.level?" · "+item.level:item.value?" · "+item.value:"")));addEvidence(el,item.evidence);details.append(el);
    }
    evidenceBox.append(details);
  }
  $("edit-dialog").showModal();
}
async function saveEdit(event){
  event.preventDefault();const payload=formJob(event.currentTarget);
  // Only submit changed fields for an existing record, so an email update that
  // arrives while editing notes cannot be overwritten by an unchanged form value.
  if(editingOriginal){
    for(const key of Object.keys(payload))if((payload[key]??"")===(editingOriginal[key]??""))delete payload[key];
  }
  try{await request(editingId?"/api/jobs/"+editingId:"/api/jobs",{method:editingId?"PATCH":"POST",body:JSON.stringify(payload)});$("edit-dialog").close();await refresh();showToast(editingId?"Changes saved.":"Opportunity added.");}
  catch(err){showToast(err.message,true);}
}
// One scheduling entry point; clicking an existing calendar event is a shortcut.
let scheduleOriginal=null;
function selectScheduleJob(){
  const id=Number($("schedule-select").value);
  scheduleOriginal=jobs.find(job=>job.id===id)||null;
  const fields=["deadline","follow_up_date","interview_at","next_action"];
  if(scheduleOriginal)fillForm($("schedule-form"),Object.fromEntries(fields.map(f=>[f,scheduleOriginal[f]??""])));
}
function openSchedule(jobId=null,suggestion=null){
  if(!jobs.length){showToast("Add an application before scheduling a date.",true);return;}
  const select=$("schedule-select");select.replaceChildren();
  [...jobs].sort((a,b)=>a.company.localeCompare(b.company)||a.title.localeCompare(b.title)).forEach(job=>{
    const option=node("option",job.company+" · "+job.title);option.value=String(job.id);select.append(option);
  });
  if(jobId&&jobs.some(job=>job.id===jobId))select.value=String(jobId);
  selectScheduleJob();
  if(suggestion&&scheduleOriginal){
    const values={};
    if(suggestion.interview_at&&!scheduleOriginal.interview_at)values.interview_at=suggestion.interview_at;
    if(suggestion.follow_up_date&&!scheduleOriginal.follow_up_date){values.follow_up_date=suggestion.follow_up_date;values.next_action="Complete assessment";}
    if(Object.keys(values).length)fillForm($("schedule-form"),values);
  }
  $("schedule-dialog").showModal();
}
async function saveSchedule(event){
  event.preventDefault();
  if(!scheduleOriginal)return;
  const payload=formJob(event.currentTarget),id=scheduleOriginal.id;
  for(const key of Object.keys(payload))if((payload[key]??"")===(scheduleOriginal[key]??""))delete payload[key];
  try{
    if(Object.keys(payload).length)await request("/api/jobs/"+id,{method:"PATCH",body:JSON.stringify(payload)});
    $("schedule-dialog").close();await refresh();showToast("Saved to your calendar.");
  }catch(err){showToast(err.message,true);}
}
// Gmail consent and automatic status updates are local and opt-in.
let gmailSuggestions=[],gmailReview=[],gmailUpdates=[],gmailState=null,gmailBusy=false;
let gmailRenderSignature="";
const dismissed=new Set();
const messageKey=m=>String(m.message_id||"")+"|"+String(m.job_id||"")+"|"+String(m.suggested_status||m.kind||"");
function shortTime(value){
  if(!value)return "Not checked yet";
  const date=new Date(value);
  if(Number.isNaN(date.getTime()))return String(value);
  return date.toLocaleString(undefined,{month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
}
function canRefreshTable(){
  return !$("edit-dialog").open && !$("schedule-dialog").open && !document.activeElement?.closest?.("#job-table, #calendar-panel, #gmail-discovery-panel");
}
async function refreshGmailStatus(){
  if(gmailBusy||discoveryBusy)return;
  gmailBusy=true;
  try{
    const [status,state]=await Promise.all([request("/api/gmail/status"),request("/api/gmail/automation")]);
    const connected=Boolean(status.connected && status.dependencies_installed);
    gmailState=state;
    $("gmail-status").textContent=connected?(state.enabled?"Auto-sync on · every 5 min":"Connected · auto-sync off"):!status.dependencies_installed?"Gmail packages not installed":!status.configured?"Gmail not set up":"Reconnect Gmail";
    $("gmail-mode").className="sync-dot"+(connected?" on":"");
    $("gmail-auto").checked=!!state.enabled;
    $("gmail-auto").disabled=!connected;
    $("gmail-scan").disabled=!connected;$("gmail-discover").disabled=!connected;
    $("gmail-disconnect").hidden=!connected;
    if(connected)applyGmailState(state);else{gmailSuggestions=[];gmailReview=[];gmailUpdates=[];gmailRenderSignature="";$("gmail-scan-summary").textContent="";renderGmailResults();}
  }catch(err){
    $("gmail-status").textContent="Gmail unavailable: "+err.message;
    $("gmail-mode").className="sync-dot";
    $("gmail-scan").disabled=true;$("gmail-auto").disabled=true;$("gmail-discover").disabled=true;
  }finally{gmailBusy=false;}
}
function applyGmailState(state){
  const scan=state.last_scan||state;
  gmailSuggestions=(scan.suggestions||[]).filter(m=>!dismissed.has(messageKey(m)));
  gmailReview=(scan.review||[]).filter(m=>!dismissed.has(messageKey(m)));
  gmailUpdates=state.updates||[];
  $("gmail-scan-summary").textContent=state.last_error?"Sync needs attention: "+state.last_error:state.last_checked?"Last checked "+shortTime(state.last_checked)+(scan.truncated?" · More emails may exist":""):"";
  const signature=JSON.stringify([gmailSuggestions,gmailReview,gmailUpdates]);
  if(signature!==gmailRenderSignature){gmailRenderSignature=signature;renderGmailResults();}
}
function mailCard(message, confidentlyMatched){
  const card=node("div","","mail-card");
  const info=node("div");
  const label=message.title?message.company+" · "+message.title:message.subject||"Recruiting email";
  info.append(node("h4",label));
  info.append(node("div",(message.subject||"")+(message.received_at?" · "+String(message.received_at).slice(0,10):""),"mail-meta"));
  if(message.sender)info.append(node("p",message.sender));
  if(message.reason)info.append(node("p",message.reason));
  if(message.evidence)addEvidence(info,String(message.evidence));
  if(message.schedule){
    const proposed=message.schedule.interview_at||message.schedule.follow_up_date;
    if(proposed)info.append(node("p","Proposed date: "+(message.schedule.interview_at?shortTime(proposed):displayDate(proposed))));
    if(message.schedule.evidence&&message.schedule.evidence!==message.evidence)addEvidence(info,message.schedule.evidence);
  }
  if(message.message_id && /^[a-zA-Z0-9_-]+$/.test(message.message_id)){
    const a=node("a","Open Gmail message ↗");a.href="https://mail.google.com/mail/u/0/#all/"+encodeURIComponent(message.message_id);a.target="_blank";a.rel="noopener noreferrer";info.append(a);
  }
  const actions=node("div","","mail-actions");
  const kind=String(message.kind||"Review").replace(/_/g," ");
  actions.append(node("span",kind,"pill neutral"));
  if(confidentlyMatched && message.suggested_status && STATUS.includes(message.suggested_status)){
    const button=node("button","Set "+message.suggested_status,"primary");
    button.addEventListener("click",async()=>{
      const job=jobs.find(x=>x.id===message.job_id);
      if(!job){showToast("This job is no longer in the tracker.",true);return;}
      if(job.status!==message.current_status){showToast("Status changed since the scan. Scan again before updating.",true);return;}

      try{
        await request("/api/jobs/"+job.id,{method:"PATCH",body:JSON.stringify({status:message.suggested_status})});
        dismissed.add(messageKey(message));gmailSuggestions=gmailSuggestions.filter(x=>x!==message);
        await refresh();renderGmailResults();showToast("Status updated. Gmail was not changed.");
      }catch(err){showToast(err.message,true);}
    });actions.append(button);
  }
  if(message.schedule&&message.job_id&&(message.schedule.interview_at||message.schedule.follow_up_date)){
    const reviewDate=node("button","Review date","secondary");reviewDate.addEventListener("click",()=>openSchedule(message.job_id,message.schedule));actions.append(reviewDate);
  }
  const dismiss=node("button","Dismiss","text-btn");
  dismiss.addEventListener("click",async()=>{
    if(!message.message_id){showToast("No email ID available. Sync again.",true);return;}
    dismiss.disabled=true;
    try{
      await request("/api/gmail/dismiss",{method:"POST",body:JSON.stringify({confirmed:true,message_id:message.message_id})});
      for(const item of [...gmailSuggestions,...gmailReview])if(item.message_id===message.message_id)dismissed.add(messageKey(item));
      gmailSuggestions=gmailSuggestions.filter(x=>x.message_id!==message.message_id);
      gmailReview=gmailReview.filter(x=>x.message_id!==message.message_id);
      renderGmailResults();
      showToast("Dismissed permanently.");
    }catch(err){showToast(err.message,true);dismiss.disabled=false;}
  });
  actions.append(dismiss);card.append(info,actions);return card;
}
function renderGmailResults(){
  const suggested=$("gmail-suggestions"),review=$("gmail-review"),updates=$("gmail-updates");
  suggested.replaceChildren();review.replaceChildren();updates.replaceChildren();
  const pending=gmailSuggestions.length+gmailReview.length;
  $("gmail-review-details").hidden=!pending;
  $("gmail-review-label").textContent=pending+" email"+(pending===1?"":"s")+" to review";
  $("gmail-updates-details").hidden=!gmailUpdates.length;
  $("gmail-updates-label").textContent="Recent automatic updates ("+gmailUpdates.length+")";
  gmailSuggestions.forEach(message=>suggested.append(mailCard(message,true)));
  gmailReview.forEach(message=>review.append(mailCard(message,false)));
  gmailUpdates.slice(0,10).forEach(update=>{
    const row=node("div","","sync-history-row");
    const left=node("div");
    const isSchedule=update.kind==="schedule";
    const caption=isSchedule?(update.label||"Calendar date added")+" · "+(update.interview_at?shortTime(update.interview_at):displayDate(update.follow_up_date)):(update.previous_status?update.previous_status+" → ":"")+update.status+" · "+shortTime(update.received_at||update.date);
    left.append(node("strong",update.company+" · "+update.title),node("small",caption));
    if(update.subject){const detail=node("details");detail.append(node("summary",update.subject));if(update.evidence)detail.append(node("p",update.evidence));if(update.message_id&&/^[a-zA-Z0-9_-]+$/.test(update.message_id)){const a=node("a","View email ↗");a.href="https://mail.google.com/mail/u/0/#all/"+encodeURIComponent(update.message_id);a.target="_blank";a.rel="noopener noreferrer";detail.append(a);}left.append(detail);}
    row.append(left,node("span",isSchedule?"✓ Calendar":"✓ "+update.status,"pill "+(isSchedule?"Received":update.status)));updates.append(row);
  });
}
async function scanGmail(){
  if(gmailBusy)return;
  const button=$("gmail-scan");gmailBusy=true;button.disabled=true;$("gmail-auto").disabled=true;button.textContent="Syncing…";
  try{
    const result=await request("/api/gmail/scan",{method:"POST",body:JSON.stringify({confirmed:true})});
    applyGmailState(result.automation||{...result,last_checked:new Date().toISOString()});
    await refresh();showToast("Gmail synced.");
  }catch(err){$("gmail-scan-summary").textContent=err.message;showToast(err.message,true);}
  finally{gmailBusy=false;button.textContent="Sync now";await refreshGmailStatus();}
}
async function toggleGmailAuto(){
  if(gmailBusy)return;
  const enabled=$("gmail-auto").checked;
  if(enabled && !confirm("Enable read-only Gmail checks every five minutes while JobScope runs, and automatically update clearly matched application statuses? Uncertain matches stay for review.")){
    $("gmail-auto").checked=false;return;
  }
  gmailBusy=true;$("gmail-auto").disabled=true;$("gmail-scan").disabled=true;
  try{
    const state=await request("/api/gmail/automation",{method:"POST",body:JSON.stringify({enabled,confirmed:true})});
    applyGmailState(state);
    showToast(enabled?"Auto-sync enabled.":"Auto-sync paused.");
  }catch(err){$("gmail-auto").checked=!enabled;showToast(err.message,true);}
  finally{gmailBusy=false;await refreshGmailStatus();}
}
let discoveryCandidates=[],discoveryBusy=false;
function renderDiscovery(candidates){
  const list=$("gmail-discovery-list");list.replaceChildren();
  for(const candidate of candidates){
    const row=node("label","","discovery-row");
    const check=node("input");check.type="checkbox";check.checked=true;check.dataset.candidateId=candidate.candidate_id;
    const label=node("span","","discovery-info");
    label.append(node("strong",candidate.title),node("small",candidate.company+(candidate.requisition_id?" · "+candidate.requisition_id:"")+(candidate.received_at?" · "+shortTime(candidate.received_at):"")));
    if(candidate.work_term)label.append(node("small",candidate.work_term+(candidate.work_term_source==="default"?" · Default, verify term":"")));
    if(candidate.evidence){const detail=node("details");detail.append(node("summary","Receipt evidence"),node("p",candidate.evidence));label.append(detail);}
    row.append(check,label);list.append(row);
    check.addEventListener("change",discoverySelection);
  }
  $("gmail-import").hidden=!candidates.length;
  discoverySelection();
}
function selectedCandidates(){
  return Array.from($("gmail-discovery-list").querySelectorAll("input:checked")).map(el=>el.dataset.candidateId);
}
function discoverySelection(){
  const selected=selectedCandidates().length;
  $("gmail-import").disabled=discoveryBusy||!selected;
  $("gmail-import").textContent="Import "+selected+" application"+(selected===1?"":"s");
}
async function discoverGmail(){
  if(gmailBusy||discoveryBusy)return;
  if(!confirm("Search recent Gmail application receipts for jobs missing from JobScope? You'll choose what to import."))return;
  discoveryBusy=true;$("gmail-discover").disabled=true;
  $("gmail-discovery-panel").hidden=false;$("gmail-discover-summary").textContent="Looking for application receipts…";
  discoveryCandidates=[];renderDiscovery([]);
  try{
    const result=await request("/api/gmail/discover",{method:"POST",body:JSON.stringify({confirmed:true})});
    discoveryCandidates=result.candidates||[];
    $("gmail-discover-summary").textContent=discoveryCandidates.length?discoveryCandidates.length+" untracked receipt"+(discoveryCandidates.length===1?"":"s")+" found. Review the list before importing.":"No new matching job receipts found."+(result.truncated?" Search was limited; other emails may exist.":"");
    renderDiscovery(discoveryCandidates);
  }catch(err){$("gmail-discover-summary").textContent=err.message;showToast(err.message,true);}
  finally{discoveryBusy=false;$("gmail-discover").disabled=false;discoverySelection();}
}
async function importGmail(){
  const candidate_ids=selectedCandidates();
  if(discoveryBusy||!candidate_ids.length)return;
  discoveryBusy=true;discoverySelection();
  try{
    const result=await request("/api/gmail/import",{method:"POST",body:JSON.stringify({confirmed:true,candidate_ids})});
    const skipped=result.skipped||[],imported=result.imported||[];
    $("gmail-discover-summary").textContent=imported.length+" imported"+(skipped.length?" · "+skipped.length+" skipped ("+skipped.map(x=>x.reason).filter(Boolean).join("; ")+")":"")+".";
    const selected=new Set(candidate_ids);discoveryCandidates=discoveryCandidates.filter(x=>!selected.has(x.candidate_id));
    renderDiscovery(discoveryCandidates);await refresh();showToast(imported.length+" application"+(imported.length===1?"":"s")+" added to the tracker.");
  }catch(err){$("gmail-discover-summary").textContent=err.message;showToast(err.message,true);}
  finally{discoveryBusy=false;discoverySelection();}
}
function initializeGmail(){
  $("gmail-scan").addEventListener("click",scanGmail);
  $("gmail-discover").addEventListener("click",discoverGmail);
  $("gmail-discover-close").addEventListener("click",()=>{$("gmail-discovery-panel").hidden=true;});
  $("gmail-import").addEventListener("click",importGmail);
  $("gmail-auto").addEventListener("change",toggleGmailAuto);
  $("gmail-disconnect").addEventListener("click",async()=>{
    if(!confirm("Remove the local Gmail authorization and pause automatic checks?"))return;
    try{
      await request("/api/gmail/disconnect",{method:"POST",body:JSON.stringify({confirmed:true})});
      gmailSuggestions=[];gmailReview=[];gmailUpdates=[];renderGmailResults();await refreshGmailStatus();
      showToast("Local Gmail authorization removed.");
    }catch(err){showToast(err.message,true);}
  });
  renderGmailResults();
  void refreshGmailStatus();
  // Only fetch local state here; the Python server owns the Gmail polling schedule.
  const refreshWorkspace=async()=>{if(document.hidden)return;await refreshGmailStatus();if(canRefreshTable())await refresh();};
  setInterval(refreshWorkspace,30000);
  window.addEventListener("focus",refreshWorkspace);
}
const SAMPLE = `Company: Northstar Analytics (fictional)
Job Title: Summer Software Developer Intern
Location: Toronto, ON
Duration: 4–8 months
Application Deadline: January 18, 2027
Applications close at 11:59 PM on the day prior to the deadline.

Must-have:
Currently enrolled at a Canadian post-secondary institution studying computer science.
Knowledge of Python, SQL, Git and unit testing.
Strong skills in Excel and PowerPoint.

Nice-to-have:
Familiarity with Agile development and UML.

Required Documents:
Submit your resume and academic transcript in one PDF document.
A cover letter is optional.`;
document.querySelectorAll(".nav-item").forEach(btn=>btn.addEventListener("click",()=>showView(btn.dataset.view)));
document.querySelectorAll("[data-go]").forEach(btn=>btn.addEventListener("click",()=>showView(btn.dataset.go)));
$("quick-analyze").addEventListener("click",()=>{showView("analyzer");$("posting-url").focus();});
$("quick-import-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const url=$("quick-url").value.trim();
  if(!url)return;
  showView("analyzer");$("posting-url").value=url;
  await importURL();
});
$("today-label").textContent=new Date().toLocaleDateString(undefined,{weekday:"short",month:"short",day:"numeric"});
$("posting").addEventListener("input",event=>{if(event.isTrusted)lastImport=null;$("char-count").textContent=$("posting").value.length.toLocaleString()+" / 30,000";});
$("sample").addEventListener("click",()=>{lastImport=null;$("posting-url").value="";$("import-info").className="import-info";$("import-info").textContent="Fictional sample loaded."; if($("posting-details"))$("posting-details").open=true;$("posting").value=SAMPLE;$("posting").dispatchEvent(new Event("input"));});
$("analyze-btn").addEventListener("click",analyze);
$("import-btn").addEventListener("click",importURL);
$("posting-url").addEventListener("input",()=>{lastImport=null;});
$("save-form").addEventListener("submit",saveNew);
$("job-search").addEventListener("input",renderTable);
$("status-filter").addEventListener("change",renderTable);
$("manual-add").addEventListener("click",()=>openEditor());
$("schedule-job").addEventListener("click",()=>openSchedule());
$("schedule-select").addEventListener("change",selectScheduleJob);
$("schedule-form").addEventListener("submit",saveSchedule);
$("schedule-close").addEventListener("click",()=>$("schedule-dialog").close());
$("schedule-cancel").addEventListener("click",()=>$("schedule-dialog").close());
$("edit-form").addEventListener("submit",saveEdit);
$("close-dialog").addEventListener("click",()=>$("edit-dialog").close());
$("cancel-dialog").addEventListener("click",()=>$("edit-dialog").close());
request("/api/config").then(config=>{
  $("use-ai").disabled=!config.ai_available;
  $("ai-note").textContent=config.ai_available?"If enabled, posting text is sent to OpenAI and may incur API charges.":"Local rules mode is available without an API key.";
}).catch(()=>{});
refresh();
// Save only non-sensitive self-reported comparison settings on this browser.
const profileFields=["year","grad","months","known-skills"];
try{
  const saved=JSON.parse(localStorage.getItem("jobscope-profile")||"{}");
  profileFields.forEach(id=>{if(typeof saved[id]==="string")$(id).value=saved[id];});
  profileFields.forEach(id=>$(id).addEventListener("change",()=>localStorage.setItem("jobscope-profile",JSON.stringify(Object.fromEntries(profileFields.map(key=>[key,$(key).value]))))));
}catch(_){}
initializeGmail();
const initial=location.hash.slice(1);
if(["dashboard","analyzer","tracker","inbox"].includes(initial))showView(initial);else showView("tracker");
receiveCapture();
