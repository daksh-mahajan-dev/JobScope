const assert=require("node:assert/strict");
const vm=require("node:vm");
const fs=require("node:fs");
const path=require("node:path");
const app=fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8");
const html=fs.readFileSync(path.join(__dirname,"../static/index.html"),"utf8");
assert(html.indexOf('class="panel tracker-panel"')<html.indexOf('class="panel sync-panel"'));
assert(html.indexOf('class="panel tracker-panel"')<html.indexOf('class="panel calendar-panel"'));
class El {
  constructor(tag,text="",cls=""){Object.assign(this,{tag,textContent:text,className:cls,children:[],dataset:{},listeners:{},value:""});}
  append(...children){this.children.push(...children)}
  replaceChildren(){this.children=[]}
  setAttribute(){}
  addEventListener(name,fn){this.listeners[name]=fn}
}
const area=new El('div'),caption=new El('p'),search=new El('input'),filter=new El('select');
const jobs=[
 {id:1,company:"A",title:"Developer",status:"Received"},
 {id:2,company:"B",title:"Analyst",status:"Saved"},
 {id:3,company:"C",title:"Developer",status:"Applied"},
 {id:4,company:"D",title:"Developer",status:"Interview"},
 {id:5,company:"E",title:"Analyst",status:"Saved"},
 {id:6,company:"F",title:"Developer",status:"Rejected"}
];
for(const job of jobs)job.work_term="4 months";
const elements={"job-table":area,"tracker-caption":caption,"job-search":search,"status-filter":filter};
const context={jobs,$:id=>elements[id],STATUS:["Saved","Applied","Received","Interview","Offer","Rejected","Withdrawn"],node:(...args)=>new El(...args),JobScopeCalendar:{upcomingActions:()=>[],dayKey:()=>""},empty:()=>new El('empty'),request:async()=>{},refresh:async()=>{},showToast:()=>{}};
vm.createContext(context);
vm.runInContext(app.slice(app.indexOf("function renderTable()"),app.indexOf("function openEditor(")),context);
const render=()=>vm.runInContext("renderTable()",context);
const bodies=()=>area.children[0].children[0].children.slice(1);
const groups=()=>bodies().map(x=>[x.dataset.status,x.children.length-1]);
render();
assert.deepEqual(groups(),[["Interview",1],["Saved",2],["Applied",1],["Received",1],["Rejected",1]]);
assert.equal(caption.textContent,"6 of 6 opportunities");
assert.equal(bodies()[1].children[0].children[0].children[0].children[2].textContent,"2");
filter.value="Received";render();assert.deepEqual(groups(),[["Received",1]]);
filter.value="";search.value="Analyst";render();assert.deepEqual(groups(),[["Saved",2]]);
search.value="";jobs[1].status="Received";render();
assert.deepEqual(groups(),[["Interview",1],["Saved",1],["Applied",1],["Received",2],["Rejected",1]]);
console.log("PASS: tracker above calendar, correct grouped status/counts, status changes regroup, search and status filters work.");
