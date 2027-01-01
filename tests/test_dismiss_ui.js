const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const src=fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8");
const core=src.slice(src.indexOf("function mailCard("),src.indexOf("function renderGmailResults()"));
const message={message_id:"mail1",kind:"Review",subject:"Old receipt"};
function node(tag,text="",cls=""){return {tag,textContent:text,cls,children:[],append(...args){this.children.push(...args)},addEventListener(event,fn){this[event]=fn;}};}
let requests=[],rendered=0,fail=true;
const sandbox={
  node,message,gmailSuggestions:[message],gmailReview:[message,{message_id:"mail2"}],dismissed:new Set(),messageKey:m=>m.message_id,
  STATUS:[],showToast(){},renderGmailResults(){rendered++},encodeURIComponent,
  request:async(path,opts)=>{requests.push({path,data:JSON.parse(opts.body)});if(fail)throw Error("offline");return {dismissed:true};},
};
vm.createContext(sandbox);vm.runInContext(core,sandbox);
(async()=>{
 const card=vm.runInContext("mailCard(message,false)",sandbox);
 const button=card.children.at(-1).children.at(-1);
 await button.click();
 assert.equal(sandbox.gmailReview.length,2);
 fail=false;
 await button.click();
 assert.deepEqual(requests.at(-1),{path:"/api/gmail/dismiss",data:{confirmed:true,message_id:"mail1"}});
 assert.equal(sandbox.gmailSuggestions.length,0);
 assert.equal(sandbox.gmailReview.length,1);
 assert.equal(rendered,1);
 console.log("PASS: dismissal only hides the message after persistent server acknowledgement.");
})().catch(err=>{console.error(err);process.exitCode=1;});
