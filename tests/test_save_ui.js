// Regression test for event.currentTarget becoming null after an awaited request.
// Run: node tests/test_save_ui.js
const fs = require("node:fs");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname,"../static/app.js"),"utf8");
const save = source.slice(source.indexOf("async function saveNew("),source.indexOf("function renderTable()"));
let reset=false, refreshed=false, view="", notification="", error=false;
const form={reset(){reset=true;}};
const event={currentTarget:form,preventDefault(){}};
const panel={hidden:false};
const sandbox={
  event, lastAnalysis:{}, formJob:()=>({company:"Example Company",title:"Intern"}),
  request:async()=>{event.currentTarget=null;return {id:1};},
  showToast:(msg,isError=false)=>{notification=msg;error=isError;},
  $:id=>id==="save-form"?form:panel,
  refresh:async()=>{refreshed=true;},showView:v=>{view=v;},
};
(async()=>{
  await vm.runInNewContext(save+"\nsaveNew(event);",sandbox);
  assert.equal(reset,true); assert.equal(refreshed,true);
  assert.equal(view,"tracker"); assert.equal(panel.hidden,true);
  assert.equal(notification,"Opportunity saved.");assert.equal(error,false);
  console.log("PASS: save completes even after the browser clears event.currentTarget.");
})().catch(err=>{console.error(err);process.exitCode=1;});
