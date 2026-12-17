"""Verify a release without any credentials or network access."""
import argparse,collections,hashlib,json,re
from pathlib import Path
def verify(folder,gold=None):
    def require(ok,what):
        if not ok:raise ValueError(what)
    index=json.loads((folder/"manifest.json").read_bytes())
    require(set(index)=={"summary.json","original.jsonl","provisional.jsonl","pending.jsonl","README.md"},"release scope")
    for f,d in index.items():require(hashlib.sha256((folder/f).read_bytes()).hexdigest()==d,f)
    stats=json.loads((folder/"summary.json").read_bytes())
    rows={}
    allowed=set("id subject reason status decision reviewed_type has_key has_answer_scan blind_usable review_complete confidence crop_checked option_recovery_candidate scan_candidate solve_parse review_parse main_score_included".split())
    for name in ("original","provisional","pending"):
        chunk=[json.loads(b) for b in (folder/(name+".jsonl")).read_bytes().splitlines()]
        require(len(chunk)==stats["counts"][name],name)
        for x in chunk:
            i=x["id"]
            require(set(x)==allowed and x["status"]==name and not x["main_score_included"],"fields "+i)
            require(i not in rows and re.fullmatch("[A-Za-z0-9_-]+",i),"duplicate or invalid ID")
            if name!="pending":
                require(x["review_complete"] and x["confidence"]=="high" and x["has_key"]==(name=="original"),"eligibility "+i)
                require(not x["has_answer_scan"] and x["reason"]!="missing_choices","ineligible item")
            if name=="provisional":require(x["blind_usable"],"missing blind solution")
            rows[i]=x
    require(len(rows)==stats["scope"]==879,"coverage")
    require(sum(r["has_key"] for r in rows.values())==370 and sum(r["has_answer_scan"] for r in rows.values())==35,"sources")
    require(sum(r["crop_checked"] for r in rows.values())==stats["stages"]["crop"],"original crops")
    require(collections.Counter(r["decision"] for r in rows.values())==stats["decision"],"reason totals")
    if gold:
        require(hashlib.sha256(gold.read_bytes()).hexdigest()==stats["original_gold_sha256"],"gold version")
        keys=[x for x in json.loads(gold.read_bytes()) if x["reason"]]
        require({k["id"]:k["reason"] for k in keys}=={i:x["reason"] for i,x in rows.items()},"gold ids")
    print("OK",len(rows),"unique IDs",stats["counts"])
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--gold",type=Path)
    a=p.parse_args();verify(a.folder,a.gold)
