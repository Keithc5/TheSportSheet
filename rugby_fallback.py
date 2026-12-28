"""Conservative alternate final-score adapter for dated Sky rugby results.

A permission/robots denial, failed download, ambiguous match or changed markup
means no result is accepted. All matches must have an explicit FT marker.
"""
import datetime as dt
import re
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
import score_merge as merge

URL="https://www.skysports.com/rugby-union/results"
UA="TheSportSheet/1.1 (+https://github.com/Keithc5/TheSportSheet)"
class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True); self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.skip+=1
        if tag in ("div","li","p","h2","h3","h4","section","br"):self.parts.append("\n")
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.skip=max(0,self.skip-1)
        if tag in ("div","li","p","h2","h3","h4","section"):self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip:self.parts.append(data+" ")
def get():
    p=urllib.robotparser.RobotFileParser("https://www.skysports.com/robots.txt")
    req=urllib.request.Request(p.url,headers={"User-Agent":UA})
    with urllib.request.urlopen(req,timeout=10) as r:p.parse(r.read(300000).decode("utf-8").splitlines())
    if not p.can_fetch(UA,URL):raise PermissionError("robots denied rugby results")
    if p.crawl_delay(UA) and p.crawl_delay(UA)>60:raise PermissionError("crawl delay exceeds refresh budget")
    with urllib.request.urlopen(urllib.request.Request(URL,headers={"User-Agent":UA}),timeout=12) as r:
        raw=r.read(3_000_001)
    if len(raw)>3_000_000:raise ValueError("oversized result page")
    parser=Text();parser.feed(raw.decode("utf-8",errors="replace"));return "".join(parser.parts)
def parse(text,targets,now):
    # Dates are explicit month/year headings followed by weekday/day headings.
    # Limit each candidate to its dated section and exact normalized team pair.
    months={dt.date(2000,i,1).strftime("%B").lower():i for i in range(1,13)}
    month_pattern="|".join(months)
    lines=[" ".join(l.split()) for l in text.splitlines() if l.strip()]
    day=None;month=None;year=None;sections={}
    for line in lines:
        m=re.fullmatch(rf"({month_pattern})\s+(20\d\d)",line,re.I)
        if m:month=months[m[1].lower()];year=int(m[2]);day=None;continue
        d=re.fullmatch(rf"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\s+(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_pattern})(?:\s+(20\d\d))?",line,re.I)
        if d:
            try:day=dt.date(int(d[3] or year),months[d[2].lower()],int(d[1]))
            except (TypeError,ValueError):day=None
            continue
        if day:sections.setdefault(day,[]).append(line)
    found=[]
    for target in targets:
        kickoff=merge.kickoff(target)
        if not kickoff:continue
        day=kickoff.astimezone(merge.TZ).date()
        if day not in sections:continue
        text=" ".join(sections[day])
        # Exact kickoff in local UK/Ireland time plus two scores and FT.
        aliases=merge.names(target)
        if len(aliases)!=2:continue
        name_parts=re.split(r"\s+(?:vs\.?|v\.?|versus)\s+",target["name"],flags=re.I)
        choices=[]
        for i,a in enumerate(aliases):
            vals={name_parts[i],a,*[k for k,v in merge.RUGBY_ALIASES.items() if v==a]}
            choices.append("(?:"+"|".join(re.escape(v) for v in sorted(vals,key=len,reverse=True))+")")
        a,b=choices; clock=kickoff.astimezone(merge.TZ).strftime("%H:%M")
        matches=set()
        for first,second,reverse in [(a,b,False),(b,a,True)]:
            pattern=rf"(?<!\w){first}\s+(\d{{1,3}})\s+(\d{{1,3}})\s+{clock}\s+{second}\s+FT\b"
            for m in re.finditer(pattern,text,re.I):
                score=tuple(map(int,m.groups()));matches.add(score[::-1] if reverse else score)
        if len(matches)==1:
            score=matches.pop();found.append({**target,"completed":True,"result":" – ".join(map(str,score)),
                "match_status":"STATUS_FINAL","result_source":URL,"result_checked_at":now.isoformat(),
                "result_verification":"independent-provider-final","result_sources":[{"provider":"sky-rugby","url":URL,"field":"final_score"}]})
    return found
