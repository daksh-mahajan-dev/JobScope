"""Local, evidence-first job-posting extraction. Pure functions, easy to test."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

MONTHS = r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
DATE_RE = re.compile(rf"\b(?:20\d{{2}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}/\d{{1,2}}/20\d{{2}}|(?:{MONTHS})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?[,]?\s+20\d{{2}})\b", re.I)
TERM_RE = re.compile(r"\b(\d{1,2})\s*(?:[-–—]|to|or)\s*(\d{1,2})(\+)?\s*[- ]?months?\b|\b(\d{1,2})\s*[- ]?months?\b", re.I)
DOC_NAMES = {
    "Résumé / CV": r"\b(?:r[eé]sum[eé]|cv|curriculum vitae)s?\b",
    "Academic transcript": r"\b(?:academic\s+)?transcripts?\b",
    "Cover letter": r"\bcover\s+letters?\b",
    "Portfolio": r"\bportfolio\b",
    "References": r"\b(?:professional|academic|personal|employment|work)\s+references?\b|\b(?:references?|referees?)\s+(?:required|must be|contact details|contact information)\b|\b(?:submit|provide|include|upload)\s+(?:two|three|[2-3]|your|a list of)?\s*references?\b",
    "PLUM Profile screenshot": r"\bplum\s+profile\b",
    "One-way video interview": r"\bone[-– ]way\s+video\s+interview\b",
    "Combined PDF": r"\b(?:one|single|combined)\s+(?:pdf|file|document)\b|\b(?:same|in one)\s+pdf\b",
}
SKILLS = {
    "Python": r"\bpython\b", "C++": r"(?<!\w)c\+\+(?!\w)", "Java": r"\bjava\b",
    "JavaScript": r"\bjavascript\b", "SQL": r"\bsql\b", "Excel": r"\bexcel\b",
    "PowerPoint": r"\bpowerpoint\b", "Word": r"\b(?:microsoft|ms)\s+word\b|\bword,\s*(?:outlook|excel|powerpoint)\b",
    "Outlook": r"\boutlook\b", "Git": r"\bgit(?:hub)?\b", "Version control": r"\b(?:version control|code management tooling|source control)\b",
    "REST APIs": r"\b(?:rest(?:ful)?\s+apis?|http apis?)\b", "FastAPI": r"\bfastapi\b",
    "React": r"\breact\b", "HTML/CSS": r"\b(?:html5?|css3?)\b", "Testing": r"\b(?:testing|unit tests?|automated tests?|test coverage|pytest)\b",
    "SDLC": r"\b(?:sdlc|software development life cycle|software development lifecycle)\b",
    "Agile": r"\bagile\b", "Waterfall": r"\bwaterfall\b", "Iterative development": r"\biterative\b",
    "UML": r"\b(?:uml|unified modeling language)\b", "Power BI": r"\bpower\s*bi\b",
    "Tableau": r"\btableau\b", "Data analysis": r"\b(?:data analys(?:is|t)|data analytics)\b",
    "Communication": r"\bcommunication\b", "Teamwork": r"\b(?:teamwork|collaboration)\b",
    "Figma": r"\bfigma\b", "FigJam": r"\bfigjam\b", "Snowflake": r"\bsnowflake\b",
    "Networking": r"\bnetworking\b", "Databases": r"\bdatabases?\b",
    "Data modeling": r"\bdata model(?:l)?ing\b", "AutoCAD": r"\bautocad\b",
    "SolidWorks": r"\bsolidworks\b", "AWS": r"\baws\b", "TypeScript": r"\btypescript\b",
    "Node.js": r"\bnode(?:\.js|js)\b", "Linux": r"\blinux\b",

}
def normalize(text: str) -> str:
    return " ".join(text.casefold().split())

def clean_lines(text: str) -> list[str]:
    return [line.strip(" \t-•*#_") for line in text.splitlines() if line.strip(" \t-•*#_")]

def quote(line: str) -> str:
    return line[:700]

def date_value(value: str) -> str | None:
    value = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", value, flags=re.I).replace(",", "").replace(".", "")
    value = re.sub(r"\bSept\b", "Sep", value, flags=re.I)
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(value, fmt).date().isoformat()
        except ValueError:
            pass
    return None

def field(value: Any = None, evidence: str = "") -> dict:
    return {"value": value, "evidence": evidence}

def labelled(lines: list[str], pattern: str) -> dict:
    for i, line in enumerate(lines):
        m = re.match(rf"^(?:{pattern})\s*:\s*(.*)$", line, re.I)
        if m:
            value = m.group(1).strip()
            if value:
                return field(value[:180], quote(line))
            if i + 1 < len(lines):
                return field(lines[i + 1][:180], quote(line + "\n" + lines[i + 1]))
    return field()

def extract_deadline(lines: list[str]) -> tuple[dict, list[str]]:
    candidates = []
    warnings = []
    previous_day = ""
    for i, line in enumerate(lines):
        if re.search(r"\b(?:day prior|day before|previous day)\b", line, re.I) and re.search(r"deadline|application", line, re.I):
            previous_day = line
        if not re.search(r"deadline|apply (?:by|before)|applications? (?:close|due|accepted until)|closing date", line, re.I):
            continue
        search = line
        if not DATE_RE.search(search) and i + 1 < len(lines) and len(lines[i+1]) < 90:
            search += "\n" + lines[i+1]
        for match in DATE_RE.finditer(search):
            parsed = date_value(match.group())
            if parsed:
                candidates.append((parsed, quote(search)))
    if not candidates:
        return field(), ["No complete, explicit application deadline located. Confirm the employer's posting."]
    if previous_day:
        # Deduct one day only from the metadata date specifically labelled "Application Deadline".
        meta = [(d, e) for d, e in candidates if re.match(r"application deadline\s*:", e, re.I)]
        if meta:
            for d, e in meta:
                adjusted = (date.fromisoformat(d) - timedelta(days=1)).isoformat()
                candidates.append((adjusted, quote(e + "\n" + previous_day)))
                warnings.append("Posting states cutoff is the day before the displayed deadline. Verify the time and timezone.")
    if len(set(d for d, _ in candidates)) > 1:
        warnings.append("Multiple deadline dates detected; earliest candidate displayed as a precaution. Confirm before relying on it.")
    d, source = min(candidates, key=lambda x: x[0])
    if re.search(r"\b\d{1,2}/\d{1,2}/20\d{2}\b",source):
        warnings.append("Numeric deadline interpreted as month/day/year. Verify date format with employer.")
    return field(d, source), warnings

def _date_span_months(start, end):
    # A May-August term counts four calendar months; exact dates are approximated
    # by elapsed time, rounded to nearest month (with explicit evidence).
    if not start or not end or end < start:
        return None
    count=round(((end-start).days+1)/30.4375)
    return count if 1 <= count <= 24 else None

def extract_term(lines: list[str]) -> dict:
    # Explicit labelled duration is stronger evidence than a broad role title.
    labelled_terms=[]; other=[]; start=None; end=None; start_line=end_line=""
    for line in lines:
        duration=bool(re.match(r"^(?:(?:contract|internship|work term|employment)\s+)?(?:term|duration|length|term length)\s*:",line,re.I))
        if re.search(r"\bstart date(?:\s+to\s+end date)?\s*:",line,re.I):
            values=[date_value(m.group()) for m in DATE_RE.finditer(line)]
            if values and values[0]:
                start=date.fromisoformat(values[0]);start_line=line
                if len(values)>1 and values[1] and re.search(r"end date",line,re.I):
                    end=date.fromisoformat(values[1]);end_line=line
        if re.match(r"^(?:expected\s+)?end date\s*:",line,re.I):
            match=DATE_RE.search(line)
            if match and date_value(match.group()):
                end=date.fromisoformat(date_value(match.group()));end_line=line
        if duration:
            mrange=re.search(rf"\b({MONTHS})\s*(20\d{{2}})?\s*(?:[-–—]|to)\s*({MONTHS})\s+(20\d{{2}})\b",line,re.I)
            if mrange:
                first,sy,last,ey=mrange.groups()
                def month(x): return datetime.strptime(x[:3].title(),"%b").month
                f,l=month(first),month(last); y2=int(ey); y1=int(sy or y2-(f>l))
                n=(y2-y1)*12+l-f+1
                if 1<=n<=24: labelled_terms.append(({"min":n,"max":n},line))
        if not duration and not re.search(r"co.?op|intern|work term|duration|contract|employment length|term length",line,re.I) and not re.fullmatch(r"\s*\d{1,2}(?:\s*[-–—]\s*\d{1,2})?\s*months?\s*",line,re.I):
            continue
        # Do not turn a graduation window or prior experience requirement into an internship length.
        if re.search(r"\b(?:graduat\w*|experience|prior|previous|within)\b",line,re.I) and not duration and not re.search(r"\b(?:duration|work term|months? internship|months? co.?op)\b",line,re.I):
            continue
        for m in TERM_RE.finditer(line):
            a,b=(int(m.group(1)),int(m.group(2))) if m.group(1) else (int(m.group(4)),int(m.group(4)))
            if not 1<=a<=b<=24: continue
            value={"min":a,"max":b}
            if m.group(3): value.update(max=None,typical_max=b)
            if re.search(r"\bor\b",m.group(),re.I): value["options"]=[a,b]
            target=labelled_terms if duration else other
            if not any(v==value for v,_ in target):target.append((value,line))
    if labelled_terms:
        value,line=labelled_terms[0]
        result=field(value,quote(line))
        if any(v!=value for v,_ in labelled_terms[1:]+other):
            result["warning"]="Different work-term lengths appear in the posting. The explicitly labelled term is shown; confirm before relying on it."
        return result
    if start and end:
        n=_date_span_months(start,end)
        if n: return field({"min":n,"max":n,"approximate":True},quote(start_line+("\n"+end_line if start_line!=end_line else "")))
    if other:
        # Alternatives written on separate lines (e.g., 3-4 or 12-16 months).
        ranged=sorted(other,key=lambda item:item[0]["min"])
        if len(ranged)>1 and all(v["max"] is not None and not v.get("options") for v,_ in ranged):
            pairs=[[v["min"],v["max"]] for v,_ in ranged]
            if all(pairs[i][1]<pairs[i+1][0] for i in range(len(pairs)-1)):
                return field({"min":pairs[0][0],"max":pairs[-1][1],"ranges":pairs},quote("\n".join(line for _,line in ranged)))
        return field(other[0][0],quote(other[0][1]))
    return field()

def extract_documents(lines: list[str]) -> list[dict]:
    found = {}
    required_section = False
    resume_waived = any(re.search(r"\b(?:do\s+not\s+require|not\s+required|instead\s+of\s+submitting\s+(?:a\s+)?traditional)\b",l,re.I) and re.search(DOC_NAMES["Résumé / CV"],l,re.I) for l in lines)
    for line in lines:
        if re.match(r"^(required documents|application documents)\b", line, re.I):
            required_section = True
        elif re.match(r"^(nice.to.have|what.s in it|description|job skills|inclusion|about |equal opportunity)", line, re.I):
            required_section = False
        cue = required_section or re.search(r"\b(?:required|must|submit|upload|include|attach|provide|documents?|application package)\b", line, re.I)
        if re.search(r"\b(?:complete|upload|save|submit)\b",line,re.I):
            for name in ("PLUM Profile screenshot","One-way video interview"):
                if re.search(DOC_NAMES[name],line,re.I):
                    found[name]={"name":name,"level":"required","evidence":quote(line)}
        if not cue:
            continue
        optional = bool(re.search(r"\b(?:optional|nice.to.have|if available|not required)\b", line, re.I))
        for name, pattern in DOC_NAMES.items():
            if name in ("PLUM Profile screenshot","One-way video interview") or (name=="Résumé / CV" and resume_waived): continue
            if re.search(pattern, line, re.I):
                item = {"name": name, "level": "optional" if optional else "check posting", "evidence": quote(line)}
                if name == "Combined PDF" and not any(re.search(DOC_NAMES[n], line, re.I) for n in ("Résumé / CV", "Academic transcript", "Cover letter")):
                    if not required_section:
                        continue
                if not optional and (required_section or re.search(r"\b(?:required|must|need to|ensure|mandatory)\b", line, re.I)):
                    item["level"] = "required"
                if name not in found or item["level"] == "required":
                    found[name] = item
    return list(found.values())

def extract_skills(lines: list[str]) -> list[dict]:
    found = {}
    level = "mentioned"
    for line in lines:
        if re.match(r"^(?:must.have|required (?:skills|qualifications)|minimum qualifications|basic qualifications|requirements|do you have the skills and requirements)\b", line, re.I):
            level = "required"
        elif re.match(r"^(?:nice.to.have|preferred|desirable|assets)\b", line, re.I):
            level = "preferred"
        elif re.match(r"^(?:what.s in it|about |benefits|additional job|inclusion|job skills)\b", line, re.I):
            level = "mentioned"
        for name, pattern in SKILLS.items():
            if re.search(pattern, line, re.I):
                priority = {"required": 3, "preferred": 2, "mentioned": 1}
                if name not in found or priority[level] > priority[found[name]["level"]]:
                    found[name] = {"name":name, "level":level, "evidence":quote(line)}
    return list(found.values())

def assess_eligibility(lines: list[str], term: dict, profile: dict) -> list[dict]:
    checks = []
    weeks = term["value"]
    available = profile.get("months")
    if weeks:
        compatible = available in weeks["options"] if "options" in weeks else any(low<=available<=high for low,high in weeks["ranges"]) if available and "ranges" in weeks else bool(available and weeks["min"] <= available and (weeks["max"] is None or available <= weeks["max"]))
        if weeks["max"] is None:
            compatible=False # flexible/unspecified upper bound needs human review
        description=(" or ".join(f"{a}–{b}" if a!=b else str(a) for a,b in weeks["ranges"]) if "ranges" in weeks else
                     " or ".join(str(x) for x in weeks["options"]) if "options" in weeks else
                     f'{weeks["min"]}–{weeks["typical_max"]}+' if weeks["max"] is None else
                     str(weeks["min"]) + ("–"+str(weeks["max"]) if weeks["min"]!=weeks["max"] else ""))
        status = "review" if not available or weeks["max"] is None or weeks.get("approximate") else ("matches" if compatible else "possible mismatch")
        checks.append({"label":"Work-term length", "status":status, "evidence":term["evidence"],
                       "detail":f"Posting indicates {description} months; your availability: {available or 'not entered'}. Verify approximate or flexible durations."})
    else:
        checks.append({"label":"Work-term length", "status":"review","evidence":"","detail":"Not extracted; verify the posting."})
    for line in lines:
        if re.search(r"\b(?:currently enrolled|enrolled in|currently pursuing|pursuing a degree|returning to (?:school|studies)|post.secondary (?:student|institution))\b", line, re.I):
            checks.append({"label":"Student / return-to-school requirement", "status":"review", "evidence":quote(line), "detail":"Confirm that your program and return-to-study status satisfy this requirement."})
            break
    year = profile.get("year")
    for line in lines:
        m = re.search(r"\b(?:second|2nd|third|3rd|fourth|4th)[ -]year\b", line, re.I)
        if m and re.search(r"\b(?:must|required|at least|or above|or higher|minimum|only|students in)\b", line, re.I):
            needed = {"second":2,"2nd":2,"third":3,"3rd":3,"fourth":4,"4th":4}[m.group().split("-")[0].split(" ")[0].lower()]
            checks.append({"label":"Year of study", "status":"possible mismatch" if year and year < needed else "review", "evidence":quote(line), "detail":"Review the stated year-of-study restriction."})
            break
    for line in lines:
        if re.search(r"graduat(?:e|ion|ing)|degree completion", line, re.I) and re.search(r"20\d{2}", line):
            years = [int(x) for x in re.findall(r"\b20\d{2}\b", line)]
            grad = profile.get("grad_year")
            outside = grad and len(years)>=2 and not min(years) <= grad <= max(years)
            checks.append({"label":"Graduation window","status":"possible mismatch" if outside else "review","evidence":quote(line),"detail":"Confirm exact dates in graduation requirement; the tool only compares explicit years."})
            break
    for line in lines:
        if re.search(r"work authorization|legally (?:eligible|authorized)|sponsor(?:ship)?|citizen(?:ship)?|permanent residen", line, re.I):
            checks.append({"label":"Work authorization", "status":"review","evidence":quote(line),"detail":"Confirm immigration/work authorization requirements yourself."})
            break
    checks.append({"label":"Final eligibility", "status":"review", "evidence":"", "detail":"No automatic acceptance decision. Check all requirements, including any details the analyzer missed."})
    return checks

def analyze_rules(text: str, profile: dict | None = None) -> dict:
    lines = clean_lines(text)
    deadline, warnings = extract_deadline(lines)
    term = extract_term(lines)
    if term.get("warning"): warnings.append(term["warning"])
    documents = extract_documents(lines)
    skills = extract_skills(lines)
    known = {normalize(skill) for skill in (profile or {}).get("known_skills", []) if skill.strip()}
    if known:
        for skill in skills:
            skill["profile_match"] = "listed" if normalize(skill["name"]) in known else "not listed"
    if not documents:
        warnings.append("No document requirement detected. This does not establish that documents are optional.")
    return {
        "mode":"rules", "company":labelled(lines, r"company|employer|organization"),
        "title":labelled(lines,r"job title|position|role|title"),
        "location":labelled(lines,r"location|city"),
        "deadline":deadline, "work_term":term, "documents":documents, "skills":skills,
        "eligibility":assess_eligibility(lines,term,profile or {}),
        "warnings":warnings, "ai_findings":[],
    }

def evidence_is_real(evidence: str, posting: str) -> bool:
    return bool(evidence.strip()) and normalize(evidence) in normalize(posting)
