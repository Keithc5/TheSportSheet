"""Conservative public Masters match-table reader; no live frames treated as finals."""
import datetime as dt
import re
from collections import defaultdict
from html.parser import HTMLParser
import score_merge as merge
URL="https://finals.snooker.org/res/index.asp?event=2560"
CATEGORY="snooker-masters"
FIRST=dt.date(2027,1,10)
LAST=dt.date(2027,1,17)
class Table(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.skip+=1
        if not self.skip and tag=="tr":self.parts.append("\n@row\n")
        if not self.skip and tag in ("td","th"):self.parts.append("\n@cell\n")
    def handle_endtag(self,tag):
        if tag in ("script","style"):self.skip=max(0,self.skip-1)
        if not self.skip and tag=="tr":self.parts.append("\n@endrow\n")
    def handle_data(self,data):
        if not self.skip:self.parts.append(data+" ")

def player(value):
    value=re.sub(r"\s*\[\d+\]\s*$","",value).strip()
    if not re.fullmatch(r"[A-Za-zÀ-ž][A-Za-zÀ-ž'’ .-]{2,60}",value):return None
    if value.lower() in ("to be decided","tbc","tbd"):return None
    return {"Mark J Williams":"Mark Williams"}.get(value,value)
def parse(text):
    if not re.search(r"\bMasters\b",text,re.I) or not re.search(r"10\s*[-–‑]\s*17\s+Jan(?:uary)?\s+2027",text,re.I):return []
    rows=[];stage=None;best=None
    for block in text.split("@row")[1:]:
        block=block.split("@endrow")[0]
        cells=[" ".join(c.split()) for c in block.split("@cell")[1:]]
        cells=[c for c in cells if c]
        if not cells:continue
        header=re.fullmatch(r"(Round 1|Quarterfinals|Semifinals|Final)\s*\([^)]*Best of\s+(11|19)\)",cells[0],re.I)
        if header:
            stage=header[1].lower();best=int(header[2]);continue
        if not stage:continue
        for i,separator in enumerate(cells):
            if separator.lower()=="v" and 0<i<len(cells)-1:
                a,b=player(cells[i-1]),player(cells[i+1])
                stamp=next((x for x in cells[i+2:] if re.fullmatch(r"2027-01-\d{2} \d{2}:\d{2}:\d{2}Z",x)),None)
                if not a or not b or not stamp:continue
                when=merge.timestamp(stamp)
                if when and FIRST<=when.date()<=LAST:rows.append(dict(name=a+" vs "+b,stage=stage,best_of=best,start=when.isoformat()))
            elif separator in ("-","–") and 2<=i<len(cells)-2:
                a,b=player(cells[i-2]),player(cells[i+2])
                if not a or not b or not cells[i-1].isdigit() or not cells[i+1].isdigit():continue
                sa,sb=int(cells[i-1]),int(cells[i+1])
                wins=best//2+1
                if max(sa,sb)==wins and min(sa,sb)<wins:
                    rows.append(dict(name=a+" vs "+b,stage=stage,best_of=best,result=f"{sa} – {sb}"))
    return rows

def stage_of(event):
    detail=event.get("detail","").lower()
    if "first round" in detail:return "round 1"
    if "quarter-final" in detail:return "quarterfinals"
    if "semi-final" in detail:return "semifinals"
    if "final" in detail:return "final"
    return None

def audit(events,text,now):
    rows=parse(text);index=defaultdict(list)
    targets=[e for e in events if e.get("category")==CATEGORY and merge.kickoff(e)
             and FIRST<=merge.kickoff(e).astimezone(merge.TZ).date()<=LAST and stage_of(e)]
    for row in rows:
        index[(row["stage"],frozenset(merge.names(row)))].append(row)
    report=dict(source=URL,source_rows=len(rows),targets=len(targets),matched=0,
                conflicts=[],unmatched=[],updated_finals=0,exact_start_times=0,verified_finals=0)
    changed=0
    for event in targets:
        key=stage_of(event),frozenset(merge.names(event))
        matches=index.get(key,[])
        if not matches:
            report["unmatched"].append(event["name"]);continue
        if len(matches)!=1 or sum((stage_of(x),frozenset(merge.names(x)))==key for x in targets)!=1:
            report["conflicts"].append(dict(name=event["name"],reason="ambiguous match rows"));continue
        row=matches[0];report["matched"]+=1
        if row.get("start"):
            if merge.kickoff(event)==merge.timestamp(row["start"]):report["exact_start_times"]+=1
            else:report["conflicts"].append(dict(name=event["name"],reason="kickoff disagreement",sheet=event["start"],source=row["start"]))
            continue
        if merge.kickoff(event)>now or merge.STOP.search(str(event.get("match_status",""))):continue
        score=merge.scores(row.get("result"))
        if merge.names(event)!=merge.names(row):score=score[::-1]
        if event.get("completed"):
            if merge.scores(event.get("result"))==score:report["verified_finals"]+=1
            else:report["conflicts"].append(dict(name=event["name"],reason="final score disagreement",source=row["result"],sheet=event.get("result")))
        elif merge.attach_score(event,{**event,"completed":True,"result":" – ".join(map(str,score)),
                                      "match_status":"STATUS_FINAL","result_source":URL,"result_verification":"independent-provider-final",
                                      "result_sources":[{"provider":"snooker.org-public","url":URL,"field":"final_score"}]},now):
            changed+=1;report["updated_finals"]+=1;report["verified_finals"]+=1
    report["status"]="empty-or-unparsed" if not rows else "partial" if report["conflicts"] or report["unmatched"] else "ok"
    return changed,report
