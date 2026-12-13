"""Download just the matched vision projector. Verifies the Unsloth file before use."""
import argparse, hashlib, json, subprocess
from pathlib import Path
config=json.loads(Path(__file__).with_name("models.json").read_bytes())
ap=argparse.ArgumentParser()
ap.add_argument("--out",type=Path,required=True)
ap.add_argument("--sizes",nargs="+",choices=config,default=["0.8b","2b","4b","9b"])
ap.add_argument("--proxy")
args=ap.parse_args()
args.out.mkdir(parents=True,exist_ok=True)
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
fail=[]
for size in args.sizes:
    dst=args.out/("mmproj-"+size+"-F16.gguf")
    expected=config[size][1]
    if dst.is_file():
        if sha(dst)!=expected: raise ValueError(str(dst)+" does not match")
        continue
    partial=dst.with_suffix(".part")
    for domain in ("huggingface.co","hf-mirror.com","huggingface.co"):
        url="https://"+domain+"/unsloth/Qwen3.5-"+size.upper()+"-GGUF/resolve/main/mmproj-F16.gguf?download=true"
        print("Downloading",size,domain,flush=True)
        cmd=["curl","--proto","=https","--proto-redir","=https","-sSfL","--connect-timeout","15","--max-time","900","--speed-time","45","--speed-limit","4096","-C","-","--output",str(partial)]
        r=subprocess.run(cmd+(["--proxy",args.proxy] if args.proxy else [])+[url])
        if partial.is_file() and sha(partial)==expected:
            partial.rename(dst)
            print(size,"verified",dst.stat().st_size,flush=True)
            break
        if r.returncode==0 and partial.is_file():
            print("hash mismatch",partial.stat().st_size,flush=True)
            partial.rename(partial.with_suffix("."+sha(partial)[:16]+".mismatch"))
    else:
        fail.append(size)
if fail: raise SystemExit("Incomplete for "+str(fail))
