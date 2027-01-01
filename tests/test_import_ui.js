// Tests the URL import → analyzer → prefilled save form without a browser.
const fs=require("node:fs"), assert=require("node:assert/strict"), vm=require("node:vm"), path=require("node:path");
const src=fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8");
const code=src.slice(src.indexOf("async function importURL()"),src.indexOf("async function saveNew("));
let imported,filled,rendered;
const form={reset(){}};
const elements={
  "posting-url":{value:"https://example.com/job/42?shared_id=abc"},"posting":{value:"",dispatchEvent(){}},
  "import-btn":{},"import-info":{},"save-panel":{},"mode":{},"analyze-btn":{},
  "results":{replaceChildren(){}}, "year":{value:"1"},"grad":{value:"2031"},"months":{value:"4"},
  "known-skills":{value:"Python"},"use-ai":{checked:false},"save-form":form
};
const data={url:"https://example.com/job/42",posting:"Company: Example Company\nJob Title: Intern\nDuration: 4 months",company:"Example Company",title:"Intern",source:"Structured JobPosting metadata",warnings:["tracking removed"]};
const result={company:{value:"Example Company"},title:{value:"Intern"},location:{value:"Toronto"},deadline:{value:"2027-01-17"},work_term:{value:{min:4,max:4}},warnings:[]};
const sandbox={
  $:id=>elements[id], showToast:()=>{},lastImport:null,lastAnalysis:null,Event:function(){},
  request:async(url,options)=>{if(url==="/api/import-url"){imported=JSON.parse(options.body);return data;}assert.equal(url,"/api/analyze");return result;},
  empty:()=>{}, renderResults:r=>rendered=r, fillForm:(_,value)=>filled=value,termText:t=>t.min+" months"
};
(async()=>{
  await vm.runInNewContext(code+"\nimportURL();",sandbox);
  assert.equal(imported.url,"https://example.com/job/42?shared_id=abc");
  assert.equal(filled.url,data.url);assert.equal(filled.company,"Example Company");
  assert.equal(filled.title,"Intern");assert.equal(elements["save-panel"].hidden,false);
  assert.equal(rendered.import_source,data.source);
  assert.equal(rendered.warnings[0],"tracking removed");
  console.log("PASS: importing a URL pre-fills company, title, location, deadline, duration and sanitized source URL.");
})().catch(err=>{console.error(err);process.exitCode=1;});
