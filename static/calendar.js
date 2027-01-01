/* The calendar uses date-only local keys, never UTC conversion for application deadlines. */
(function(root){
  "use strict";
  const terminal=new Set(["Rejected","Withdrawn","Offer"]);
  const pad=n=>String(n).padStart(2,"0");
  function dayKey(d){return d.getFullYear()+"-"+pad(d.getMonth()+1)+"-"+pad(d.getDate());}
  function localDay(value){const [y,m,d]=value.split("-").map(Number);return new Date(y,m-1,d,12);}
  function prettyDay(value){return localDay(value).toLocaleDateString(undefined,{month:"short",day:"numeric"});}
  function prettyTime(value){if(!value)return "";const d=new Date(value);return isNaN(d.getTime())?"":d.toLocaleTimeString(undefined,{hour:"numeric",minute:"2-digit"});}
  function events(jobs){
    const items=[];
    for(const job of jobs){
      const add=(kind,date,caption,time=null)=>{if(date&&/^\d{4}-\d{2}-\d{2}$/.test(date))items.push({kind,date,caption,time,job});};
      if(job.status==="Saved")add("deadline",job.deadline,"Apply by deadline");
      if(!terminal.has(job.status)&&job.follow_up_date)add("followup",job.follow_up_date,job.next_action||"Follow up");
      if(job.interview_at&&job.status!=="Withdrawn")add("interview",job.interview_at.slice(0,10),"Interview",job.interview_at);
    }
    return items.sort((a,b)=>a.date.localeCompare(b.date)||(a.time||"").localeCompare(b.time||"")||a.job.company.localeCompare(b.job.company));
  }
  function actionItems(items,today){
    // Past interviews remain on the calendar as history, not overdue tasks.
    return items.filter(e=>e.kind!=="interview"||(!terminal.has(e.job.status)&&e.date>=today));
  }
  function upcomingActions(jobs,today){
    const scheduled=actionItems(events(jobs),today).map(e=>
      e.kind==="interview"?{...e,caption:e.job.next_action&&!e.job.follow_up_date?e.job.next_action:"Prepare for interview"}:e);
    // A real task can have no date. Show it without inventing a calendar event.
    const unscheduled=jobs.filter(j=>!terminal.has(j.status)&&j.next_action&&!j.follow_up_date&&
      !(j.interview_at&&j.interview_at.slice(0,10)>=today)&&
      !(j.next_action==="Prepare for interview"&&j.interview_at&&j.interview_at.slice(0,10)<today))
      .map(job=>({kind:"task",date:null,caption:job.next_action,time:null,job}));
    return [...scheduled,...unscheduled];
  }
  function monthGrid(year,month){
    const first=new Date(year,month,1,12);
    const count=new Date(year,month+1,0,12).getDate();
    const cells=Math.ceil((first.getDay()+count)/7)*7;
    return Array.from({length:cells},(_,i)=>{const d=new Date(year,month,1+i-first.getDay(),12);return {date:dayKey(d),number:d.getDate(),inMonth:d.getMonth()===month};});
  }
  function urgency(event,today){return event.date<today?"Overdue":event.date===today?"Today":prettyDay(event.date);}
  function render(rootEl,jobs,{onEdit,today=new Date()}={}){
    const doc=rootEl.ownerDocument;
    const make=(tag,text="",cls="")=>{const x=doc.createElement(tag);if(text)x.textContent=text;if(cls)x.className=cls;return x;};
    let month=new Date(today.getFullYear(),today.getMonth(),1,12),selected=null;
    let source=jobs;
    const label=rootEl.querySelector("#calendar-month"), grid=rootEl.querySelector("#calendar-grid"), list=rootEl.querySelector("#next-actions"), heading=rootEl.querySelector("#action-label");
    const todayKey=dayKey(today);
    function renderAll(){
      const items=events(source);grid.replaceChildren();list.replaceChildren();
      label.textContent=month.toLocaleDateString(undefined,{month:"long",year:"numeric"});
      ["S","M","T","W","T","F","S"].forEach((d,i)=>{const cell=make("div",d,"weekday");cell.setAttribute("aria-label",["Sunday","Monday","Tuesday","Wednesday","Thursday","Friday","Saturday"][i]);grid.append(cell);});
      const byDate=new Map();
      for(const e of items){if(!byDate.has(e.date))byDate.set(e.date,[]);byDate.get(e.date).push(e);}
      for(const cell of monthGrid(month.getFullYear(),month.getMonth())){
        const matched=byDate.get(cell.date)||[];
        const button=make("button","","day"+(cell.inMonth?"":" outside")+(cell.date===todayKey?" today":"")+(cell.date===selected?" selected":""));
        button.type="button";button.setAttribute("aria-label",cell.date+(matched.length?", "+matched.length+" event"+(matched.length===1?"":"s"):""));button.setAttribute("aria-pressed",String(cell.date===selected));
        button.append(make("span",String(cell.number),"day-number"));
        const markers=make("span","","day-markers");
        for(const kind of [...new Set(matched.map(e=>e.kind))])markers.append(make("span","","event-dot "+kind));
        if(matched.length)markers.append(make("small",String(matched.length)));
        button.append(markers);
        button.addEventListener("click",()=>{selected=selected===cell.date?null:cell.date;renderAll();});
        grid.append(button);
      }
      const queue=selected?items.filter(e=>e.date===selected):upcomingActions(source,todayKey);
      heading.textContent=selected?"On "+prettyDay(selected):"Next actions";
      rootEl.querySelector("#calendar-reset").hidden=!selected;
      const visible=selected?queue:queue.slice(0,6);
      if(!visible.length){list.append(make("p",selected?"Nothing scheduled for this day.":"No dates yet. Use Schedule to add a follow-up or interview.","calendar-empty"));}
      for(const event of visible){
        const row=make("button","","action-row");row.type="button";
        const info=make("span","","action-info");
        info.append(make("strong",event.caption),make("small",event.job.company+" · "+event.job.title+(event.time?" · "+prettyTime(event.time):"")));
        const date=make("span",!event.date?"No date set":selected&&event.date<todayKey?prettyDay(event.date):urgency(event,todayKey),"action-date"+(!selected&&event.date&&event.date<todayKey?" late":""));
        row.append(make("span","","event-dot "+event.kind),info,date);
        row.addEventListener("click",()=>onEdit?.(event.job));list.append(row);
      }
      if(!selected&&queue.length>6)list.append(make("p","+"+(queue.length-6)+" more scheduled · select a calendar day.","calendar-empty"));
    }
    const prev=rootEl.querySelector("#calendar-prev"),next=rootEl.querySelector("#calendar-next"),reset=rootEl.querySelector("#calendar-reset"),todayBtn=rootEl.querySelector("#calendar-today");
    prev.onclick=()=>{month=new Date(month.getFullYear(),month.getMonth()-1,1,12);selected=null;renderAll();};
    next.onclick=()=>{month=new Date(month.getFullYear(),month.getMonth()+1,1,12);selected=null;renderAll();};
    todayBtn.onclick=()=>{month=new Date(today.getFullYear(),today.getMonth(),1,12);selected=todayKey;renderAll();};
    reset.onclick=()=>{selected=null;renderAll();};
    renderAll();
    return {update(records){source=records;renderAll();}};
  }
  const exported={dayKey,monthGrid,events,actionItems,upcomingActions,urgency,render};
  if(typeof module!=="undefined"&&module.exports)module.exports=exported;
  else root.JobScopeCalendar=exported;
})(typeof globalThis!=="undefined"?globalThis:this);
