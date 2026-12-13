"""Validate complete models, refresh the local report, and create submission archives."""
import argparse, hashlib, json, zipfile, os, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent

def pack(out,archive,files):
    tmp=out/(archive+".tmp")
    with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=4) as z:
        for src,name in files.items():z.write(src,name)
    with zipfile.ZipFile(tmp) as z:
        if sorted(z.namelist())!=sorted(files.values()) or z.testzip():raise ValueError(archive)
        for src,name in files.items():
            if hashlib.sha256(z.read(name)).digest()!=hashlib.sha256(src.read_bytes()).digest():
                raise ValueError(name)
    os.replace(tmp,out/archive)
    print(archive,len(files),"verified files",(out/archive).stat().st_size,"bytes")
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--work",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--sizes",nargs="+",default=["0.8b","2b","4b","9b"])
    a=ap.parse_args()
    out=a.out
    complete=[s for s in a.sizes if (out/"raw"/s/"complete.json").is_file()]
    if not complete:raise SystemExit("No finished models")
    for f in ("test_score","score","verify","report"):
        command=[sys.executable,str(HERE/(f+".py"))]
        if f!="test_score":command+=["--work",str(a.work),"--out",str(out)]
        if f=="score":command+=["--sizes",*a.sizes]
        subprocess.run(command,check=True)
    comp=json.loads((out/"comparison.json").read_bytes())
    if not comp["all_complete"]:
        print("Provisional results only; submission packaging will wait for all selected models.")
        return
    documents={out/"predictions"/m["file"]:m["file"] for m in comp["models"]}
    if len(documents)!=len(a.sizes):raise ValueError("Missing model")
    pack(out,"K12-3000-Predictions.zip",documents)
    items=[out/f for f in ("report.html","review.html","comparison.json","checks.json","dataset-audit.json","review-index.json")]
    items+=list(documents)+sorted((out/"review-figures").iterdir())
    for m in comp["models"]:
        items+=[out/"raw"/m["model"]/f for f in ("run.json","complete.json","raw.jsonl")]
    paths={f:f.relative_to(out).as_posix() for f in items}
    for f in HERE.iterdir():
        if f.suffix in (".py",".md",".json"):paths[f]="scripts/evaluation/"+f.name
    pack(out,"K12-3000-local-review.zip",paths)
if __name__=="__main__":main()
