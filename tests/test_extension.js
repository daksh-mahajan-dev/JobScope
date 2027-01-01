// Focused Chrome-capture and single-click transport tests using mock DOM / Chrome APIs.
const fs=require("node:fs"), path=require("node:path"), vm=require("node:vm"),assert=require("node:assert/strict");
const dir=path.join(__dirname,"../extension");
const capture=fs.readFileSync(path.join(dir,"capture.js"),"utf8");
const manifest=JSON.parse(fs.readFileSync(path.join(dir,"manifest.json"),"utf8"));
const text="Job description: Join our team as a summer developer intern for four months. Requirements: Python, unit testing, a résumé and transcript. Responsibilities: collaborate with developers.";
function mockPage(pathname="/job/42",selection=""){
 const sandbox={
  location:{href:"https://jobs.northstar.example"+pathname,hostname:"jobs.northstar.example",pathname},
  window:{getSelection:()=>({toString:()=>selection})},
  document:{title:"Developer Intern | Northstar",querySelectorAll:()=>[],querySelector:selector=>{
    if(selector==='[data-automation-id="jobPostingDescription"]')return {innerText:text};
    if(selector==="h1")return {innerText:"Developer Intern"};
    if(selector==='meta[property="og:site_name"]')return {content:"Northstar"};
    return null;
  }}
 };
 return vm.runInNewContext(capture+"\ncaptureJobPosting();",sandbox);
}
(async()=>{
  assert.deepEqual(manifest.permissions,["activeTab","scripting"]);
  assert.equal(manifest.host_permissions.length,1); assert(!manifest.host_permissions.includes("<all_urls>"));
  assert(!manifest.content_scripts,"No automatic background capture");
  const result=mockPage();
  assert.equal(result.company,"Northstar");assert.equal(result.title,"Developer Intern");
  assert.equal(result.posting,text);
  assert(mockPage("/job/42/apply").error);
  const chosen=mockPage("/job/42",text+" Additional selected line.");
  assert.equal(chosen.source,"selected posting text");
  assert.equal(manifest.action.default_popup,"popup.html");
  assert(!manifest.background,"No background worker needed");
  const ids=["message","retry","import-form","details","company","title","location","deadline","work_term","source","status","notes","import","full","dashboard"];
  const elements=Object.fromEntries(ids.map(id=>[id,{value:"",hidden:false,validity:{valid:true},focus(){},addEventListener(){}}]));
  let requests=[],opened=[], failSave=false, stored=null, badges=[];
  const token="a".repeat(32);
  const draft={url:"https://jobs.northstar.example/job/42",posting:text,company:"Northstar",title:"Developer Intern",location:"Toronto",source:"Browser extension capture",warnings:[]};
  const analysis={company:{value:"Northstar"},title:{value:"Developer Intern"},location:{value:"Toronto"},deadline:{value:"2027-01-17"},work_term:{value:{min:4,max:4}},warnings:[]};
  const sandbox={
    document:{getElementById:id=>elements[id]},captureJobPosting, URL, AbortSignal,
    chrome:{tabs:{query:async()=>[{id:1,url:draft.url}],create:async({url})=>opened.push(url)},scripting:{executeScript:async()=>[{result}]},action:{setBadgeText:async({text})=>badges.push(text),setBadgeBackgroundColor:async()=>{}}},
    fetch:async(url,options)=>{
      const route=url.replace("http://127.0.0.1:8000","");
      const body=options.body?JSON.parse(options.body):undefined;
      requests.push({route,body});
      let payload;
      if(route==="/api/extension-captures")payload={token};
      else if(route.includes("/api/extension-captures/"))payload=draft;
      else if(route==="/api/extension-lookup")payload={job:stored};
      else if(route==="/api/analyze")payload=analysis;
      else if(failSave)payload={detail:"Already saved (job #1). Edit the original instead."};
      else{stored={...(route.startsWith("/api/jobs/")?stored:{}),...body,id:1};payload=stored;}
      return {ok:!(route.startsWith("/api/jobs")&&failSave),json:async()=>payload};
    }
  };
  function captureJobPosting(){}
  const popup=fs.readFileSync(path.join(dir,"popup.js"),"utf8").replace(/load\(\);\s*$/,"");
  vm.createContext(sandbox);
  vm.runInContext(popup,sandbox);
  const run=code=>vm.runInContext(code,sandbox);
  await run("load()");
  assert.equal(opened.length,0);
  assert.equal(elements.company.value,"Northstar");
  assert.equal(elements.work_term.value,"4 months");
  assert.equal(elements.deadline.value,"2027-01-17");
  assert.equal(requests.find(r=>r.route==="/api/analyze").body.use_ai,false);
  assert(!requests.some(r=>r.route==="/api/jobs"),"No save without click");
  elements.notes.value="Follow up Friday"; elements.status.value="Applied";
  elements.company.value="Northstar Inc.";
  await run("openAnalysis()");
  assert.equal(opened.length,1);
  assert(opened[0].endsWith("#analyzer"));
  assert.equal(requests.at(-1).body.draft_fields.notes,"Follow up Friday");
  assert.equal(requests.at(-1).body.draft_fields.company,"Northstar Inc.");
  assert.equal(requests.at(-1).body.draft_fields.status,"Applied");
  elements.company.value="";
  const before=requests.length;
  await run("save({preventDefault(){}})");
  assert.match(elements.message.textContent,/Enter a company/);
  assert.equal(requests.length,before);
  elements.company.value="Northstar Inc.";
  failSave=true;
  await run("save({preventDefault(){}})");
  assert.equal(elements["import-form"].hidden,false);
  assert.match(elements.message.textContent,/Already saved/);
  failSave=false;
  await run("save({preventDefault(){}})");
  assert.equal(opened.length,1,"Saving doesn't open a tab");
  assert.equal(requests.at(-1).body.notes,"Follow up Friday");
  assert.equal(requests.at(-1).body.status,"Applied");
  assert.equal(requests.at(-1).body.url,draft.url);
  assert.equal(elements["import-form"].hidden,false);
  assert.match(elements.import.textContent,/In your tracker/);
  assert.equal(elements.import.disabled,true);
  assert.match(elements.message.textContent,/Saved in Applications/);
  assert.equal(badges.at(-1),"✓");
  await run("load()");
  assert.equal(elements.notes.value,"Follow up Friday");
  assert.match(elements.message.textContent,/Already in your tracker/);
  assert.equal(elements.import.disabled,true);
  elements.notes.value="Updated note";
  await run("save({preventDefault(){}})");
  assert.equal(requests.at(-1).route,"/api/jobs/1");
  assert.equal(stored.notes,"Updated note");
  assert.equal(requests.at(-1).body.status,undefined,"Do not overwrite an auto-updated status when editing notes");
  assert.match(elements.message.textContent,/Changes saved/);
  console.log("PASS: popup prefill, no surprise tabs, explicit import, duplicate handling, notes and status transferred to full analysis.");
})().catch(e=>{console.error(e);process.exitCode=1;});
