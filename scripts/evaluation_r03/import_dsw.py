"""Check the DSW archive against its independent SHA-256, the prior protocol and the frozen question list."""
import argparse,datetime,hashlib,json,zipfile
from pathlib import Path
def require(ok,reason):
    if not ok:raise ValueError(reason)
def unpack(file,expected,out,work,baseline):
    sha=lambda b:hashlib.sha256(b).hexdigest()
    require(0 < file.stat().st_size <= 32*1024**2 and sha(file.read_bytes())==expected.lower(),"ZIP digest")
    names=["run.json","raw.jsonl","complete.json"]
    with zipfile.ZipFile(file) as z:
        require(sorted(z.namelist())==sorted(names) and sum(f.file_size for f in z.infolist())<60*1024**2,"archive layout")
        content={n:z.read(n) for n in names}
    cfg=json.loads(content["run.json"]);done=json.loads(content["complete.json"])
    old=json.loads((baseline/"records/27b/run.json").read_bytes())
    require(old["model_id"]==cfg["model_id"]=="qwen3.5:27b" and old["run_id"]=="k12-r02" and cfg["run_id"]=="k12-r03","run identity")
    require(sorted(old)==sorted(cfg) and all(old[k]==cfg[k] for k in old if k not in ("run_id","frozen_at","vision_probe")),"changed runtime or protocol")
    dt=datetime.datetime.fromisoformat
    require(dt(old["frozen_at"])<dt(cfg["frozen_at"])<=dt(done["finished_at"]),"run timestamps")
    require([p["response"].strip().lower() for p in cfg["vision_probe"]]==["red","blue"],"image checks")
    require(sha(content["raw.jsonl"])==done["raw_sha256"] and done["count"]==3000,"raw digest")
    blind=(work/"blind/questions.json").read_bytes()
    require(cfg["blind_sha256"]==sha(blind),"different data")
    questions={q["id"]:q for q in json.loads(blind)}
    rows=list(map(json.loads,content["raw.jsonl"].splitlines()))
    require(len(rows)==len(questions)==3000 and {r["id"] for r in rows}==set(questions),"question IDs")
    for r in rows:
        require(dt(cfg["frozen_at"])<=dt(r["time"])<=dt(done["finished_at"]),"answer timestamp")
        require(r["images"]==len(questions[r["id"]]["images"]) and 1<=r["attempts"]<=3,"request")
        require(r["prompt_tokens"]+r["generated"]<r["ctx"] and "reasoning_content" not in r,"response")
    target=out/"raw/27b"
    target.mkdir(parents=True,exist_ok=True)
    for n in names:
        if (target/n).exists():require((target/n).read_bytes()==content[n],"local data differs: "+n)
    for n in names:
        if not (target/n).exists():
            with (target/n).open("xb") as f:f.write(content[n])
    print("Verified 3,000 fresh 27B records",done["raw_sha256"])
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("file",type=Path);p.add_argument("--sha256",required=True)
    for name in ("out","work","baseline"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();unpack(a.file,a.sha256,a.out,a.work,a.baseline)
