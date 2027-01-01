const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const src=fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8");
const core=src.slice(src.indexOf("let discoveryCandidates="),src.indexOf("function initializeGmail()"));
function make(tag,text="",cls=""){
  return {tag,textContent:text,className:cls,children:[],dataset:{},checked:false,hidden:false,
    append(...args){this.children.push(...args)},replaceChildren(){this.children=[]},addEventListener(){},
    querySelectorAll(selector){return this.children.flatMap(child=>[...(child.tag==="input"&&child.checked?[child]:[]),...child.querySelectorAll(selector)]);}
  };
}
const ids=["gmail-discovery-list","gmail-import","gmail-discover","gmail-discovery-panel","gmail-discover-summary"];
const elements=Object.fromEntries(ids.map(id=>[id,make("div")]));
const candidates=[{candidate_id:"first",company:"BMO",title:"Developer",requisition_id:"R279999902",evidence:"We received your application",received_at:"2027-01-03"},{candidate_id:"second",company:"RBC",title:"Analyst",requisition_id:"R-0000999002",received_at:"2027-01-04"}];
let requests=[],refreshes=0;
const sandbox={
  $:id=>elements[id],node:make,shortTime:x=>x,gmailBusy:false,confirm:()=>true,showToast(){},
  request:async(url,opts)=>{requests.push({url,body:JSON.parse(opts.body)});return url.endsWith("discover")?{candidates}: {imported:[{id:1}],skipped:[]};},
  refresh:async()=>{refreshes++},
};
vm.createContext(sandbox);vm.runInContext(core,sandbox);
const run=x=>vm.runInContext(x,sandbox);
(async()=>{
 await run("discoverGmail()");
 assert.equal(requests.length,1);
 assert.equal(elements["gmail-import"].textContent,"Import 2 applications");
 assert.equal(elements["gmail-discovery-panel"].hidden,false);
 elements["gmail-discovery-list"].querySelectorAll("input:checked")[1].checked=false;
 await run("importGmail()");
 assert.equal(requests[1].url,"/api/gmail/import");
 assert.deepEqual(requests[1].body,{confirmed:true,candidate_ids:["first"]});
 assert.equal(refreshes,1);
 assert.match(elements["gmail-discover-summary"].textContent,/1 imported/);
 assert.equal(elements["gmail-discovery-list"].children.length,1);
 console.log("PASS: discovery is explicit, receipt selection respected, import updates local tracker.");
})().catch(error=>{console.error(error);process.exitCode=1;});
