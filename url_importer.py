"""Read public job URLs without browser cookies, JavaScript execution or authentication.

Every connection is pinned to a public IP, including redirects. The importer
does not fetch private-network hosts or send profile details to a website.
"""
from __future__ import annotations
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit, urljoin, parse_qsl, urlencode, quote

MAX_BYTES=2_500_000
MAX_REDIRECTS=4
TIMEOUT=12
BLOCK_QUERY={"shared_id","token","auth","access_token","session","sessionid","password","key","api_key","code","referral","referral_id","signature","sig","gh_src"}

class URLImportError(Exception):
    """A readable error for a public posting that cannot be imported."""

def sanitize_url(url: str) -> tuple[str, bool]:
    try:
        p=urlsplit(url.strip())
        if p.scheme.lower() not in ("http","https") or not p.hostname:
            raise ValueError("Enter a complete public http:// or https:// job URL.")
        if p.username or p.password:
            raise ValueError("URLs containing credentials are not accepted.")
        if p.port is not None and p.port != (443 if p.scheme.lower()=="https" else 80):
            raise ValueError("Only normal public web ports (80/443) are supported.")
        host=p.hostname.rstrip(".").encode("idna").decode("ascii").lower()
        if not host or host=="localhost" or host.endswith((".localhost",".local",".internal",".home",".lan")):
            raise ValueError("Local and private network addresses are not allowed.")
        if any(ch in host for ch in "/\\%\r\n"):
            raise ValueError("Invalid hostname.")
        query=parse_qsl(p.query,keep_blank_values=True)
        clean=[(k,v) for k,v in query if k.lower() not in BLOCK_QUERY and not k.lower().startswith(("utm_","tracking_"))]
        # Keep ordinary query parameters used by public job boards.
        netloc=f"[{host}]" if ":" in host else host
        cleaned=urlunsplit((p.scheme.lower(),netloc,quote(p.path or "/",safe="/%:@!$&'()*+,;=-._~"),urlencode(clean,doseq=True),""))
        return cleaned,len(clean)!=len(query)
    except (ValueError,UnicodeError) as exc:
        raise URLImportError(str(exc)) from exc

def public_addresses(host: str, port: int) -> list[str]:
    try:
        found=list(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(host,port,type=socket.SOCK_STREAM)))
    except OSError as exc:
        raise URLImportError("Could not resolve the public website. Check the address or paste the posting.") from exc
    if not found or any((not ipaddress.ip_address(ip).is_global or ipaddress.ip_address(ip).is_multicast or ipaddress.ip_address(ip).is_reserved) for ip in found):
        raise URLImportError("Private, local or non-public network addresses are blocked.")
    return found

class PinnedHTTP(http.client.HTTPConnection):
    def __init__(self,host,port,ip): super().__init__(host,port,timeout=TIMEOUT);self.ip=ip
    def connect(self): self.sock=socket.create_connection((self.ip,self.port),timeout=self.timeout)

class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self,host,port,ip): super().__init__(host,port,timeout=TIMEOUT,context=ssl.create_default_context());self.ip=ip
    def connect(self):
        raw=socket.create_connection((self.ip,self.port),timeout=self.timeout)
        try: self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except Exception: raw.close();raise

def fetch_public(url: str) -> tuple[str,str,str]:
    """Returns (body, MIME type, final public URL). No proxy, cookies or auth."""
    current,_=sanitize_url(url)
    for _ in range(MAX_REDIRECTS+1):
        p=urlsplit(current)
        port=443 if p.scheme=="https" else 80
        addresses=public_addresses(p.hostname,port)
        connection=None
        error=None
        for ip in addresses[:3]:
            connection=(PinnedHTTPS if p.scheme=="https" else PinnedHTTP)(p.hostname,port,ip)
            try:
                path=(p.path or "/")+("?" + p.query if p.query else "")
                connection.request("GET",path,headers={"User-Agent":"JobScope/1.1 (personal job posting reader)","Accept":"text/html, application/json;q=0.9","Accept-Encoding":"identity"})
                response=connection.getresponse()
                if response.status in (301,302,303,307,308):
                    redirect=response.getheader("Location")
                    if not redirect: raise URLImportError("The website redirected without an address.")
                    current,_=sanitize_url(urljoin(current,redirect))
                    connection.close();break
                if response.status in (401,403,429):
                    raise URLImportError("The website blocks automated reading or requires login. Open it yourself and paste the public posting text.")
                if not 200<=response.status<300:
                    raise URLImportError(f"The website returned HTTP {response.status}. Check whether the posting is still open.")
                mime=response.getheader("Content-Type","").lower()
                if "html" not in mime and "json" not in mime and "text/plain" not in mime:
                    raise URLImportError("The URL did not return a readable HTML or JSON posting.")
                body=response.read(MAX_BYTES+1)
                if len(body)>MAX_BYTES: raise URLImportError("The page is too large to read automatically. Paste the job description.")
                encoding=re.search(r"charset=([\w-]+)",mime)
                try: text=body.decode(encoding.group(1) if encoding else "utf-8",errors="replace")
                except LookupError: text=body.decode("utf-8",errors="replace")
                return text,mime,current
            except URLImportError:
                raise
            except (OSError,http.client.HTTPException,ValueError) as exc:
                error=exc
            finally:
                connection.close()
        else:
            raise URLImportError("The public website could not be reached. Check your internet connection or paste the posting.") from error
        # The inner loop only breaks on a redirect.
    raise URLImportError("Too many redirects. Paste the public job description instead.")

class PageParser(HTMLParser):
    BLOCK={"p","div","section","article","main","h1","h2","h3","h4","h5","li","ul","ol","br","tr","td","dt","dd","hr"}
    IGNORE={"style","noscript","svg","nav","footer","button"}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts=[];self.main_parts=[];self.titles=[];self.h1=[];self.meta={};self.structured=[]
        self._ignore=[];self._script=False;self._script_attrs={};self._script_parts=[];self._title=False;self._h1=False;self._main=0
    def append(self,data):
        self.parts.append(data)
        if self._main:self.main_parts.append(data)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="meta":
            key=(attrs.get("property") or attrs.get("name") or "").lower()
            if key and attrs.get("content"):self.meta[key]=attrs["content"]
        if tag=="script":
            self._script=True;self._script_attrs=attrs;self._script_parts=[];return
        if self._script:return
        if self._ignore:
            if tag in self.IGNORE:self._ignore.append(tag)
            return
        if tag in self.IGNORE:self._ignore.append(tag);return
        if tag=="title":self._title=True;return
        if tag=="h1":self._h1=True
        if tag in ("main","article"):self._main+=1
        if tag in self.BLOCK:self.append("\n")
    def handle_endtag(self,tag):
        if tag=="script" and self._script:
            raw="".join(self._script_parts).strip()
            kind=self._script_attrs.get("type","").lower()
            if raw and ("json" in kind or self._script_attrs.get("id")=="__NEXT_DATA__"):
                try:self.structured.append(json.loads(raw))
                except (json.JSONDecodeError,RecursionError):pass
            # Some public career pages embed a JSON object in a script assignment.
            elif raw and ("phApp" in raw or "__INITIAL_STATE__" in raw):
                match=re.search(r"(?:window\.)?(?:phApp|__INITIAL_STATE__)\s*=\s*(\{)",raw)
                if match:
                    try:self.structured.append(json.JSONDecoder().raw_decode(raw[match.start(1):])[0])
                    except (json.JSONDecodeError,RecursionError):pass
            self._script=False;self._script_parts=[];return
        if self._script:return
        if self._ignore:
            if tag==self._ignore[-1]:self._ignore.pop()
            return
        if tag=="title":self._title=False;return
        if tag=="h1":self._h1=False
        if tag in self.BLOCK:self.append("\n")
        if tag in ("main","article") and self._main:self._main-=1
    def handle_data(self,data):
        if self._script:self._script_parts.append(data);return
        if self._ignore:return
        if self._title:self.titles.append(data);return
        if self._h1:self.h1.append(data)
        self.append(data)

def plain(parts: list[str]) -> str:
    return "\n".join(line for line in (" ".join(x.split()) for x in "".join(parts).splitlines()) if line)

def html_text(text: str) -> str:
    parser=PageParser()
    parser.feed(text)
    return plain(parser.parts)

def dictionaries(value, max_items=8000):
    stack=[value];count=0
    while stack and count<max_items:
        current=stack.pop();count+=1
        if isinstance(current,dict):
            yield current;stack.extend(current.values())
        elif isinstance(current,list):stack.extend(current)

def value_text(value):
    if isinstance(value,str):return " ".join(html.unescape(value).split())[:180]
    if isinstance(value,dict):return value_text(value.get("name") or "")
    return ""

def location_text(value):
    if isinstance(value,list):return "; ".join(filter(None,(location_text(x) for x in value)))[:180]
    if isinstance(value,dict):
        address=value.get("address",value)
        if isinstance(address,dict):return ", ".join(filter(None,(value_text(address.get(k)) for k in ("addressLocality","addressRegion","addressCountry"))))[:180]
        return value_text(address)
    return value_text(value)

def structured_job(data):
    candidates=[]
    for item in dictionaries(data):
        kind=item.get("@type",[])
        if isinstance(kind,str):kind=[kind]
        if isinstance(kind,list) and "JobPosting" in kind and isinstance(item.get("description"),str):
            candidates.append({"company":value_text(item.get("hiringOrganization")),"title":value_text(item.get("title")),
                "location":location_text(item.get("jobLocation")),"description":html_text(item["description"]),
                "deadline":value_text(item.get("validThrough"))[:10],"source":"Structured JobPosting metadata"})
    if len({(c["company"],c["title"],c["description"]) for c in candidates})>1:
        raise URLImportError("This URL contains multiple job postings. Open an individual job and import its URL.")
    if candidates:return candidates[0]
    # Workday JSON and embedded job-data objects.
    for item in dictionaries(data):
        desc=item.get("jobDescription") or item.get("description")
        title=item.get("jobTitle") or item.get("title")
        if isinstance(desc,str) and isinstance(title,str) and len(desc)>100 and re.search(r"job|intern|co.?op|responsib|qualific|requirement",desc,re.I):
            return {"company":value_text(item.get("companyName") or item.get("hiringOrganization") or item.get("company")),
                    "title":value_text(title),"location":location_text(item.get("location") or item.get("jobLocation") or item.get("locations")),
                    "description":html_text(desc),"deadline":value_text(item.get("endDate") or item.get("validThrough"))[:10],"source":"Public job metadata"}
    return None

def workday_endpoint(url:str) -> tuple[str,str] | None:
    p=urlsplit(url)
    host=p.hostname or ""
    if not host.endswith(".myworkdayjobs.com"):return None
    match=re.search(r"/([^/]+)/job/(.+)$",p.path,re.I)
    if not match:return None
    site=match.group(1);path=match.group(2)
    tenant=host.split(".")[0]
    return urlunsplit((p.scheme,p.netloc,f"/wday/cxs/{tenant}/{site}/job/{path}","","")),tenant

def company_from_host(url:str) -> str:
    host=urlsplit(url).hostname or ""
    parts=host.split(".")
    if host.endswith(".myworkdayjobs.com"):value=parts[0]
    elif "greenhouse.io" in host or "lever.co" in host:
        path=urlsplit(url).path.strip("/").split("/")
        value=path[0] if path else ""
    elif len(parts)>=2 and parts[-2] not in ("com","co","org","net","jobs","edu"):value=parts[-2]
    else:return ""
    return value.upper() if len(value)<=4 else value.replace("-"," ").title()

def extract_html(body:str,url:str) -> dict:
    parser=PageParser();parser.feed(body)
    for data in parser.structured:
        job=structured_job(data)
        if job and len(job["description"])>=100:return job
    visible=plain(parser.main_parts) if len(plain(parser.main_parts))>250 else plain(parser.parts)
    title=value_text("".join(parser.h1)) or value_text(parser.meta.get("og:title")) or value_text("".join(parser.titles))
    company=value_text(parser.meta.get("og:site_name"))
    # Avoid assuming an applicant tracking provider is the employer.
    if company.casefold() in {"workday","greenhouse","lever","linkedin","indeed","careers","jobs"}:company=""
    if " | " in title:
        segments=title.split(" | ");title=segments[0].strip()
        if not company and len(segments)==2:company=segments[1].strip()
    if len(visible)<200 or not re.search(r"qualification|requirement|responsibilit|job description|what (?:you|will)|internship|co.?op|must.have|apply by",visible,re.I):
        raise URLImportError("The page did not expose a full job description. It may require JavaScript or sign-in. Paste the posting text instead.")
    return {"company":company,"title":title,"location":"","description":visible,"deadline":"","source":"Public webpage text"}

def import_posting(url:str) -> dict:
    saved_url,removed=sanitize_url(url)
    warnings=[]
    if removed:warnings.append("Private/referral or tracking query parameters were removed. Use the original referral link separately when applying.")
    adapter=workday_endpoint(saved_url)
    job=None
    if adapter:
        endpoint,tenant=adapter
        try:
            text,mime,_=fetch_public(endpoint)
            if "json" in mime:job=structured_job(json.loads(text))
            if job:
                job["source"]="Public Workday job data"
        except (URLImportError,json.JSONDecodeError):pass
    if not job:
        body,mime,final_url=fetch_public(saved_url)
        if "json" in mime:
            try:job=structured_job(json.loads(body))
            except json.JSONDecodeError:job=None
            if not job:raise URLImportError("The public URL did not contain a recognizable job posting. Paste its description.")
        else:job=extract_html(body,final_url)
    if len(job["description"].strip())<100:
        raise URLImportError("The imported description is incomplete. Paste the full posting.")
    suggested_company=False
    if not job["company"]:
        job["company"]=company_from_host(saved_url)
        suggested_company=bool(job["company"])
        if suggested_company:warnings.append("Company name is suggested from the employer's domain; verify it before saving.")
    # Metadata is labeled separately from body text. The reviewer may correct it.
    fields=[]
    for label,key in [("Company","company"),("Job Title","title"),("Location","location")]:
        if job[key]:fields.append(label+": "+job[key])
    if re.fullmatch(r"20\d{2}-\d{2}-\d{2}",job.get("deadline","")):
        fields.append("Application Deadline: "+job["deadline"])
        warnings.append("A deadline was read from page metadata; confirm the actual application cutoff.")
    posting="\n".join(fields)+"\n\n"+job["description"]
    if len(posting)>30000:warnings.append("Posting text was truncated to 30,000 characters. Review omitted content on the original site.")
    return {"url":saved_url,"posting":posting[:30000],"company":job["company"],"title":job["title"],"location":job["location"],"source":job["source"],"warnings":warnings,"company_suggested":suggested_company}
