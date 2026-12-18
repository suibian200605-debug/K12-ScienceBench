"""Offline checks of supplemental exports, without private reference answers."""
import json,hashlib,argparse
from pathlib import Path
from supplement import summary,GROUPS,parse,PACK,ORDER
def check(ok,where):
    if not ok:raise ValueError(where)
def read(f):return json.loads(f.read_bytes())
def lines(f):return list(map(json.loads,f.read_bytes().splitlines()))
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def verify(root,review):
    dst=root/"supplemental"
    s=read(dst/"summary.json")
    manifest=read(root/"manifest.json")
    check(s["run_id"]==manifest["run_id"]=="k12-r03" and s["config"]["pack_sha256"]==PACK,"identity")
    check(s["config"]["blind_sha256"]==manifest["blind_sha256"],"blind data")
    index=read(review/"manifest.json")
    ref={}
    for g,n in (("original",119),("provisional",57),("pending",703)):
        f=review/(g+".jsonl")
        check(sha(f)==index[f.name],"review index changed")
        group=lines(f)
        check(len(group)==n and all(r["status"]==g for r in group),"source group")
        ref.update({r["id"]:r for r in group})
    check(len(ref)==879,"IDs")
    by_model={}
    for m in manifest["models"]:
        if not m["formal"]:continue
        model=m["model"]
        check(model in ORDER and model not in by_model,"model")
        f=dst/(model+".jsonl")
        check(sha(f)==s["sha256"][f.name],"file changed")
        rows=lines(f);a={r["id"]:r for r in rows}
        check(len(rows)==879 and a.keys()==ref.keys(),"coverage")
        raw={x["id"]:x for filename in m["parts"] for x in lines(root/filename) if x["id"] in ref}
        check(raw.keys()==ref.keys(),"question join")
        for i,row in a.items():
            k=ref[i];method=row["method"];reason=row["loss_reason"];mark=row["score"]
            check(k["status"]==row["group"] and k["subject"]==row["subject"] and k["reviewed_type"]==row["reviewed_type"],i)
            check(raw[i]["score"] is None and raw[i]["eligibility"]==k["reason"],i+" main score")
            check(mark in (0,1,None) and (mark==1)==(reason is None) and (mark==0)==(reason=="incorrect"),i+" status")
            arr,err=parse(raw[i])
            if k["status"]=="pending":check(reason=="pending_review" and method is None and mark is None,i+" pending")
            elif err:check(reason==err and mark is None and method is None,i+" invalid")
            elif row["reviewed_type"].endswith("_choice"):
                check(method=="exact_choice",i)
                bad=(any(t not in ("A","B","C","D") for t in arr) or len(set(arr))!=len(arr) or (k["reviewed_type"]=="single_choice" and len(arr)!=1))
                check((mark is None)==bad and (not bad or reason=="invalid_format"),i+" choice")
            else:check(method=="blind_double_check" and (mark is not None or reason=="judge_review"),i+" review")
        check(s["models"][model]=={g:summary([x for x in rows if x["group"]==g]) for g in GROUPS},"metrics")
        by_model[model]=a
    check(by_model.keys()==s["models"].keys(),"complete models")
    for group in GROUPS:
        ids=[i for i in ref if ref[i]["status"]==group and all(rows[i]["score"] is not None for rows in by_model.values())]
        check(s["paired"][group]==dict(common_n=len(ids),models={sz:summary([rows[i] for i in ids]) for sz,rows in by_model.items()}),"paired")
    print("Verified",len(by_model)*879,"supplemental rows, all excluded from main scores")
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--release",type=Path,default=Path(__file__).resolve().parents[2]/"results/qwen3.5-k12-r03")
    ap.add_argument("--review",type=Path,default=Path(__file__).resolve().parents[2]/"results/k12-review-879")
    args=ap.parse_args();verify(args.release,args.review)
