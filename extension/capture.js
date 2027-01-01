// Executed in Chrome's isolated scripting world, only after a user clicks the icon.
// No cookies, input values, hidden form data, or background browsing are collected.
function captureJobPosting(){
  const url=location.href;
  if(!/^https?:\/\//i.test(url) || /^(localhost|127\.0\.0\.1)$/i.test(location.hostname)){
    return {error:"Open a public job posting in a normal web tab."};
  }
  if(/\/(?:login|signin|sign-in|apply|application|applications|candidatehome|candidate-home)(?:\/|$)/i.test(location.pathname) || Array.from(document.querySelectorAll('input[type="password"]')).some(el=>el.getClientRects().length>0)){
    return {error:"Open the job description, not an application or sign-in form."};
  }
  function text(value){
    if(typeof value==="string")return value.replace(/\s+/g," ").trim().slice(0,180);
    if(value && typeof value==="object")return text(value.name||"");
    return "";
  }
  function place(value){
    if(Array.isArray(value))return value.map(place).filter(Boolean).join("; ").slice(0,180);
    if(value && typeof value==="object"){
      const a=value.address||value;
      if(typeof a==="object")return [a.addressLocality,a.addressRegion,a.addressCountry].map(text).filter(Boolean).join(", ");
      return text(a);
    }return text(value);
  }
  function fromHtml(value){
    if(typeof value!=="string")return "";
    const lines=value.replace(/<\/?(?:p|li|br|div|h[1-6]|ul|ol|section)(?:\s[^>]*)?>/gi,"\n");
    const doc=new DOMParser().parseFromString(lines,"text/html");
    doc.querySelectorAll("script,style,noscript,form").forEach(el=>el.remove());
    return (doc.body.textContent||"").split("\n").map(s=>s.replace(/\s+/g," ").trim()).filter(Boolean).join("\n");
  }
  let job=null;
  for(const script of document.querySelectorAll('script[type="application/ld+json"]')){
    try{
      const stack=[JSON.parse(script.textContent||"null")];let visited=0;
      while(stack.length && visited++<5000){
        const item=stack.pop();if(!item||typeof item!=="object")continue;
        if(Array.isArray(item)){stack.push(...item);continue;}
        const types=Array.isArray(item["@type"])?item["@type"]:[item["@type"]];
        if(types.includes("JobPosting") && typeof item.description==="string"){job=item;break;}
        stack.push(...Object.values(item));
      }
    }catch(_){}
    if(job)break;
  }
  const selected=(window.getSelection()?.toString()||"").trim();
  let posting="", source="visible job description";
  const jobWords=/job description|responsibilit|qualifications?|requirements?|what (?:you|will)|internship|co.?op|what you.ll|what you need|must.have|apply by|about the role/i;
  // Prefer explicitly selected text or a recognized job-description element.
  if(selected.length>=100 && jobWords.test(selected)){posting=selected;source="selected posting text";}
  else{
    const selectors=[
      '[data-automation-id="jobPostingDescription"]',
      '[data-testid="job-description"]','[data-testid*="jobDescription"]',
      '#job-description','#jobDescription','.job-description','.jobDescription',
      '[class*="job-description"]','[class*="jobDescription"]'
    ];
    for(const selector of selectors){
      const candidate=document.querySelector(selector)?.innerText?.trim()||"";
      if(candidate.length>=100 && jobWords.test(candidate)){posting=candidate;break;}
    }
    if(!posting && job){
      posting=fromHtml(job.description);
      source="structured job description";
    }
    if(!posting){
      for(const selector of ["main","article",'[role="main"]']){
        const candidate=document.querySelector(selector)?.innerText?.trim()||"";
        if(candidate.length>=150 && /job description|responsibilit|qualifications?|requirements?|what you.ll do|what will you do|must.have|what you need/i.test(candidate)){posting=candidate;break;}
      }
    }
  }
  if(!posting || posting.length<100 || !jobWords.test(posting)){
    return {error:"Couldn't identify a job description. Highlight the posting text and click JobScope again."};
  }
  let title=text(job?.title)||text(document.querySelector('[data-automation-id="jobPostingHeader"]')?.innerText)||text(document.querySelector("h1")?.innerText)||text(document.title);
  let company=text(job?.hiringOrganization)||text(document.querySelector('meta[property="og:site_name"]')?.content);
  if(["greenhouse","workday","lever","linkedin","indeed","jobs","careers"].includes(company.toLowerCase()))company="";
  if(title.includes(" | ")){
    const parts=title.split(" | ");title=parts[0].trim();
    if(!company && parts.length===2)company=parts[1].trim();
  }
  let locationName=place(job?.jobLocation)||text(document.querySelector('[data-automation-id="locations"]')?.innerText);
  // Keep explicit metadata cutoff only when actually present on the page.
  const date=typeof job?.validThrough==="string"?job.validThrough.match(/^20\d{2}-\d{2}-\d{2}/)?.[0]:"";
  if(date)posting="Application Deadline: "+date+"\n"+posting;
  return {url,posting:posting.slice(0,29500),company,title,location:locationName,source};
}
