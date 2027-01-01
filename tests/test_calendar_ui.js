const assert=require("node:assert/strict");
const cal=require("../static/calendar.js");
const jobs=[
  {id:1,company:"A",title:"Dev",status:"Saved",deadline:"2027-01-03"},
  {id:2,company:"B",title:"Analyst",status:"Applied",deadline:"2027-01-01",follow_up_date:"2026-12-29",next_action:"Email recruiter"},
  {id:3,company:"C",title:"Dev",status:"Interview",interview_at:"2027-01-05T10:30"},
  {id:4,company:"D",title:"Dev",status:"Rejected",follow_up_date:"2027-01-02"},
  {id:5,company:"E",title:"Dev",status:"Interview",interview_at:"2026-12-21T15:00"},
];
const events=cal.events(jobs);
assert.deepEqual(events.map(e=>[e.job.id,e.kind]),[[5,"interview"],[2,"followup"],[1,"deadline"],[3,"interview"]]);
assert.deepEqual(cal.actionItems(events,"2026-12-30").map(e=>e.job.id),[2,1,3]);
assert.equal(cal.urgency(events[1],"2026-12-30"),"Overdue");
assert.equal(cal.dayKey(new Date(2027,0,1,0,1)),"2027-01-01");
assert.equal(cal.monthGrid(2027,0).filter(c=>c.inMonth).length,31);
assert.equal(cal.monthGrid(2028,1).filter(c=>c.inMonth).length,29);
assert.equal(cal.monthGrid(2027,0)[0].date,"2026-12-27");
assert.equal(cal.monthGrid(2027,0).at(-1).date,"2027-02-06");
console.log("PASS: monthly calendar boundaries, leap year, local dates, status-aware events and overdue actions.");
const pending={id:6,company:"Example",title:"Developer",status:"Interview",next_action:"Prepare for interview"};
const tasks=cal.upcomingActions([...jobs,pending],"2026-12-30");
assert.equal(tasks.find(e=>e.job.id===3).caption,"Prepare for interview");
assert.equal(tasks.find(e=>e.job.id===6).date,null);
assert(!cal.events([pending]).length,"No invented calendar dates");
assert(!cal.upcomingActions([{...pending,interview_at:"2026-12-21T15:00"}],"2026-12-30").length,"Past interviews do not remain as prep tasks");
assert(!cal.upcomingActions([{...pending,status:"Rejected"}],"2026-12-30").length);
