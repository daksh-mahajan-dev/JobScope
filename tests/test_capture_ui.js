const fs=require("node:fs"), path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const src=fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8");
const code=src.slice(src.indexOf("async function receiveCapture()"),src.indexOf("async function importURL()"));
const token="b".repeat(32);
const data={url:"https://example.com/job/1",posting:"Job description: Summer intern with Python requirements.",source:"Browser extension capture",warnings:[],draft_fields:{notes:"Follow up Friday",status:"Applied",company:"Corrected employer"}};
const elements={"import-info":{},"posting-url":{},"posting":{dispatchEvent(){}}, "use-ai":{checked:true},"posting-details":{},"save-form":{}};
let pathSeen,view,analyzed,queryRemoved,filled;
const sandbox={
 URLSearchParams,location:{search:"?capture="+token,pathname:"/"},history:{replaceState:(_,__,url)=>queryRemoved=url},
 $:id=>elements[id],showView:v=>view=v,Event:function(){},showToast(){},lastImport:null,lastAnalysis:{},fillForm:(_,fields)=>filled=fields,
 request:async url=>{pathSeen=url;return data;},analyze:async()=>{analyzed=true;assert.equal(elements["use-ai"].checked,false);}
};
(async()=>{
 await vm.runInNewContext(code+"\nreceiveCapture();",sandbox);
 assert.equal(pathSeen,"/api/extension-captures/"+token);
 assert.equal(view,"analyzer");assert.equal(queryRemoved,"/#analyzer");
 assert.equal(elements["posting-url"].value,data.url);assert.equal(elements.posting.value,data.posting);
 assert.equal(analyzed,true);
 assert.equal(filled.notes,"Follow up Friday");assert.equal(filled.status,"Applied");
 console.log("PASS: one-use capture token opens a review draft, pre-fills fields, leaves paid AI disabled.");
})().catch(e=>{console.error(e);process.exitCode=1;});
