"""Build an offline blind package, return 27B responses, or import them locally."""
import argparse,hashlib,json,zipfile,subprocess,tempfile,sys,shutil
from pathlib import Path
HERE=Path(__file__).resolve().parent
REMOTE="Qwen3.5-27B-K12-3000-blind.zip"
RETURNS=("run.json","complete.json","raw.jsonl")
README="""K12-ScienceBench 第 2 组  ·  Qwen3.5 27B 图文评测  ·  3,000 题

此压缩包只含盲测内容、推理和传输脚本。不要向服务器发送评分键或证据材料。所有程序在解压目录运行。建议使用隔离的服务器会话，保持终端持续运行。需要 Python 3.11 或更高版本、支持 Qwen3.5 多模态的 llama-server 和可用显卡。程序仅监听回环地址，权重和投影文件都按 models.json 中指定的 SHA-256 核对。

1. 检查 3,000 个 ID 和所有图片，离线即可。
   python3 run.py --blind blind --check

2. 准备 Qwen3.5-27B-Q4_K_M.gguf，取自 https://huggingface.co/unsloth/Qwen3.5-27B-GGUF 。服务器上已存在同一文件可复用。下载配套视觉组件需联网。
   python3 download_mmproj.py --out vision --sizes 27b

3. 把下面两处示例路径替换为本机实际路径。测试先做红蓝色块识别，随后执行全量推理。断点续跑时重复同一命令。
   python3 run.py --sizes 27b --blind blind --out raw --projectors vision --server /path/to/llama-server --model /path/to/Qwen3.5-27B-Q4_K_M.gguf

4. 完成后打包，仅需回传 results27.zip。
   python3 remote.py return --out raw
此包不进行评分。运行耗时取决于服务器配置，启动计费实例和释放实例由租用者控制。
"""
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("action",choices=["pack","return","import"])
    ap.add_argument("--work",type=Path)
    ap.add_argument("--out",required=True,type=Path)
    ap.add_argument("--archive",type=Path,default=Path("results27.zip"))
    a=ap.parse_args()
    if a.action=="pack":
        from run import verify
        src=a.work/"blind"
        qs,info=verify(src)
        a.out.mkdir(exist_ok=True,parents=True)
        members={f:HERE/f for f in ("models.json","run.py","remote.py","download_mmproj.py")}
        members.update({"blind/"+f:src/f for f in ("questions.json","input.json")})
        for q in qs:
            for f in q["images"]:members["blind/figures/"+f]=src/"figures"/f
        with zipfile.ZipFile(a.out/REMOTE,"w",zipfile.ZIP_DEFLATED,compresslevel=2) as z:
            z.writestr("README.txt",README)
            for name,f in members.items():z.write(f,name)
        with zipfile.ZipFile(a.out/REMOTE) as z:
            if set(z.namelist())!=set(members)|{"README.txt"} or z.testzip():raise ValueError("Bad package")
            if hashlib.sha256(z.read("blind/questions.json")).hexdigest()!=info["blind_sha256"]:raise ValueError("Input changed")
        print(REMOTE,(a.out/REMOTE).stat().st_size,sha(a.out/REMOTE))
    if a.action=="return":
        folder=a.out/"27b"
        ready=json.loads((folder/"complete.json").read_bytes())
        if ready["count"]!=3000 or ready["raw_sha256"]!=sha(folder/"raw.jsonl"):raise ValueError("Incomplete run")
        with zipfile.ZipFile(a.archive,"w",zipfile.ZIP_DEFLATED) as z:
            for f in RETURNS:z.write(folder/f,f)
        print(a.archive,sha(a.archive))
    if a.action=="import":
        from score import read,get_raw
        raw=a.out/"raw"
        raw.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=raw) as t:
            sub=Path(t)/"27b"
            sub.mkdir()
            with zipfile.ZipFile(a.archive) as z:
                if sorted(z.namelist())!=sorted(RETURNS) or any(f.file_size>100*1024**2 for f in z.infolist()):raise ValueError("Unexpected ZIP")
                for name in RETURNS:(sub/name).write_bytes(z.read(name))
            keys={k["id"]:k for k in read(a.work/"grading"/"gold.json")}
            get_raw(sub,keys,read(a.work/"blind"/"questions.json"),"27b",read(a.work/"audit.json"))
            if (raw/"27b").exists():raise FileExistsError(raw/"27b")
            sub.rename(raw/"27b")
        for name in ("score.py","report.py","verify.py"):
            args=["--sizes","0.8b","2b","4b","9b","27b"] if name=="score.py" else []
            subprocess.run([sys.executable,str(HERE/name),"--work",str(a.work),"--out",str(a.out)]+args,check=True)
if __name__=="__main__":main()
