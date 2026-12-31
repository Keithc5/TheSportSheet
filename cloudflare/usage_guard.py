"""Account-wide read-only Cloudflare free-tier early-warning monitor."""
from __future__ import annotations
import datetime as dt
import json
import os
import urllib.request

API = "https://api.cloudflare.com/client/v4/graphql"
LIMITS = {"R2 storage peak bytes": 10_000_000_000, "R2 Class A (31 days)": 1_000_000,
          "R2 Class B (31 days)": 10_000_000, "Workers requests (UTC day)": 100_000}
A = set("listbuckets putbucket listobjects putobject copyobject completemultipartupload createmultipartupload lifecyclestoragetiertransition listmultipartuploads uploadpart uploadpartcopy listparts putbucketencryption putbucketcors putbucketlifecycleconfiguration".split())
B = set("headbucket headobject getobject usagesummary getbucketencryption getbucketlocation getbucketcors getbucketlifecycleconfiguration".split())
FREE = set("deleteobject deletebucket abortmultipartupload deleteobjects".split())

OPS = """query Usage($accountTag: string!, $start: Time!, $end: Time!) {
 viewer { accounts(filter: {accountTag: $accountTag}) {
 r2OperationsAdaptiveGroups(limit: 10000, filter: {datetime_geq: $start, datetime_leq: $end}) {
 sum {requests} dimensions {actionType}
 } } } }"""
STORAGE = """query Usage($accountTag: string!, $start: Time!, $end: Time!) {
 viewer { accounts(filter: {accountTag: $accountTag}) {
 r2StorageAdaptiveGroups(limit: 10000, filter: {datetime_geq: $start, datetime_leq: $end}) {
 max {payloadSize metadataSize} dimensions {bucketName}
 } } } }"""
WORKERS = """query Usage($accountTag: string!, $start: Time!, $end: Time!) {
 viewer { accounts(filter: {accountTag: $accountTag}) {
 workersInvocationsAdaptive(limit: 1, filter: {datetime_geq: $start, datetime_leq: $end}) {
 sum {requests}
 } } } }"""

def count(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < float("inf"):
        raise ValueError("Malformed analytics count")
    return value

def operation_totals(rows):
    a=b=0
    for row in rows:
        kind="".join(c for c in row["dimensions"]["actionType"].lower() if c.isalnum())
        n=count(row["sum"]["requests"])
        if kind in A: a+=n
        elif kind in B: b+=n
        elif kind not in FREE:
            # Unknown billable operation: conservative upper bound, not a silent zero.
            a+=n; b+=n
    return a,b

def storage_peak(rows):
    # Upper bound, not exact GB-month billing: sum each bucket's recent peak.
    if not rows:
        raise ValueError("R2 storage analytics unavailable")
    return sum(count(row["max"]["payloadSize"])+count(row["max"]["metadataSize"]) for row in rows)

def severity(value,limit):
    return "critical" if value >= .95*limit else "warning" if value >= .80*limit else "ok"

def query(token,account,query_text,start,end,key):
    variables={"accountTag":account,"start":start.isoformat().replace("+00:00","Z"),"end":end.isoformat().replace("+00:00","Z")}
    req=urllib.request.Request(API,data=json.dumps({"query":query_text,"variables":variables}).encode(),
          headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=30) as resp:
            body=json.load(resp)
        if body.get("errors"): raise ValueError("Analytics API returned errors")
        accounts=body["data"]["viewer"]["accounts"]
        if len(accounts)!=1: raise ValueError("Account scope not available")
        rows=accounts[0][key]
        if not isinstance(rows,list) or len(rows)>=10000: raise ValueError("Invalid or truncated analytics")
        return rows
    except Exception:
        # Never echo credential, account ID, response bodies, or raw usage to public Actions logs.
        raise RuntimeError("Cloudflare analytics unavailable; verify token permission and plan") from None

def measure(token,account,now):
    day=now.replace(hour=0,minute=0,second=0,microsecond=0)
    a,b=operation_totals(query(token,account,OPS,now-dt.timedelta(days=31),now,"r2OperationsAdaptiveGroups"))
    peak=storage_peak(query(token,account,STORAGE,now-dt.timedelta(days=2),now,"r2StorageAdaptiveGroups"))
    def requests(start,end):
        return sum(count(row["sum"]["requests"]) for row in query(token,account,WORKERS,start,end,"workersInvocationsAdaptive"))
    return dict(zip(LIMITS,(peak,a,b,max(requests(day-dt.timedelta(days=1),day),requests(day,now)))))

def main():
    token,account=os.environ.get("CF_ANALYTICS_TOKEN"),os.environ.get("CF_ACCOUNT_ID")
    if not token or not account:
        raise SystemExit("Cloudflare usage monitor is not configured; add both secrets")
    try:
        metrics=measure(token,account,dt.datetime.now(dt.timezone.utc))
        results={name:severity(value,LIMITS[name]) for name,value in metrics.items()}
    except Exception:
        raise SystemExit("Cloudflare usage check failed; usage cannot be verified") from None
    for name,status in results.items():
        print(f"{name}: {status}")
    if any(v!="ok" for v in results.values()):
        raise SystemExit("Cloudflare free-tier threshold reached; review account dashboard")

if __name__=="__main__":
    main()
