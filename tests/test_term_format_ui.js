const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs"),path=require("node:path");
for(const relative of ["../static/app.js","../extension/popup.js"]){
 const s=fs.readFileSync(path.join(__dirname,relative),"utf8");
 const line=s.split("\n").find(l=>l.startsWith("function termText("));
 const fn=vm.runInNewContext(line+"\ntermText");
 assert.equal(fn({min:4,max:4,approximate:true}),"Approx. 4 months");
 assert.equal(fn({min:3,max:16,ranges:[[3,4],[12,16]]}),"3–4 or 12–16 months");
 assert.equal(fn({min:3,max:null,typical_max:6}),"3–6+ months");
 assert.equal(fn({min:4,max:8,options:[4,8]}),"4 or 8 months");
}
console.log("PASS: dashboard and extension display approximate, disjoint and open-ended terms.");
