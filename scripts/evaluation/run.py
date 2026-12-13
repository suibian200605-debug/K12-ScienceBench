"""Offline inference on K12-ScienceBench. Only needs the blind/ directory and local weights."""
import argparse, base64, contextlib, datetime, hashlib, http.client, itertools, json
import os, re, socket, struct, subprocess, sys, time, zlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
MODELS=json.loads((HERE/"models.json").read_bytes())
PROTOCOL={"name":"k12-3000-v1","temperature":0,"seed":42,"enable_thinking":False,"ctx":8192,
    "image_max_tokens":1024,"max_tokens":{"single_choice":12,"multiple_choice":12,"untyped":24,"fill_blank":256,"short_answer":384},
    "inference":"Qwen3.5 Q4_K_M + F16 mmproj, llama.cpp ChatML, independent prompts, no fine-tuning",
    "retries":"3 attempts only for transport or server errors; no answer retries",
    "choice_format":"grammar limited to legal option identifiers, ascending order for multiple choices",
    "fill_format":"complete response in slot order separated with full-width semicolon","short_format":"ungraded response retained"}
def require(check,msg):
    if not check:raise ValueError(msg)
def stamp():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,o):
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(o,ensure_ascii=False,indent=2),encoding="utf8")
    tmp.replace(p)
def verify(d):
    info=read(d/"input.json")
    p=d/"questions.json"
    require(sha(p)==info["blind_sha256"],"blind file digest mismatch")
    rows=read(p)
    require(len(rows)==len({x["id"] for x in rows})==info["count"]==3000,"3,000 unique IDs required")
    checked=set()
    for x in rows:
        require(set(x)=={"id","question","choices","question_type","stem_count","images"},"Unexpected field")
        require(x["question_type"] in PROTOCOL["max_tokens"] and x["stem_count"]<=len(x["images"]),x["id"])
        for name in x["images"]:
            if name in checked:continue
            require(re.fullmatch(r"[a-f0-9]{64}\.(png|jpg|webp)",name) and sha(d/"figures"/name)==name[:64],name)
            checked.add(name)
    require(len(checked)==info["unique_images"],"image count mismatch")
    print("Blind inputs verified:",len(rows),"IDs,",len(checked),"unique images",flush=True)
    return rows,info

def instruction(q):
    t=q["question_type"]
    stem=q["question"]
    keys=list(q["choices"])
    grammar=None
    if t=="single_choice": hint="单项选择题。只输出正确选项的一个大写字母，禁止解释。"
    elif t=="multiple_choice":hint="多项选择题。选出所有正确选项，按字母顺序连续输出选项字母，不加标点，不要解释。"
    elif t=="fill_blank":hint="填空题。按题目顺序直接给出各空的最终答案，空与空之间用全角分号隔开，不输出题号、空号、推理或说明，保留必要单位和数学符号。"
    elif t=="short_answer":hint="简答题。依次给出各小问的简明结论和必要依据，保留必要条件与单位。不要复述题干。"
    else:hint="题型未标注。根据题意作答，有选项时只按顺序连续输出正确选项的字母，否则简要给出最终答案。"
    if t in ("single_choice","multiple_choice") and keys:
        require(all(re.fullmatch("[A-Z]",x) for x in keys),"Unexpected option key")
        keys=sorted(keys)
        allowed=["".join(s) for k in range(1,(1 if t=="single_choice" else len(keys))+1) for s in itertools.combinations(keys,k)]
        grammar="root ::= "+" | ".join(json.dumps(s) for s in allowed)
    if q["stem_count"]:
        hint+="题干配图为图1至图"+str(q["stem_count"])+"。" if q["stem_count"]>1 else "图1为题干配图。"
    if q["choices"]:
        stem+="\n"+"\n".join(k+". "+v for k,v in q["choices"].items())
    return "请独立完成下面的高中理科试题。"+hint+"\n"+stem,grammar

def part(buf,ext):
    mime="jpeg" if ext=="jpg" else ext
    return {"type":"image_url","image_url":{"url":"data:image/"+mime+";base64,"+base64.b64encode(buf).decode("ascii")}}
def message(d,q):
    msg,grammar=instruction(q)
    if not q["images"]:return msg,grammar
    parts=[{"type":"text","text":msg}]
    for i,name in enumerate(q["images"],1):
        parts.extend([{"type":"text","text":"\n图"+str(i)+"\n"},part((d/"figures"/name).read_bytes(),name.split(".")[-1])])
    return parts,grammar
def request(port,route,data=None,timeout=180):
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)
    try:
        conn.request("POST" if data else "GET",route,
            body=json.dumps(data,ensure_ascii=False).encode() if data else None, headers={"Content-Type":"application/json"})
        res=conn.getresponse()
        obj=json.loads(res.read())
        if res.status>=400:raise RuntimeError(str(obj.get("error","HTTP "+str(res.status)))[:400])
        return obj
    finally:conn.close()
def call(port,content,grammar,n):
    params={"model":"local","messages":[{"role":"user","content":content}],"temperature":0,"seed":42,"stream":False,
            "max_tokens":n,"chat_template_kwargs":{"enable_thinking":False},"cache_prompt":False}
    if grammar:params["grammar"]=grammar
    result=request(port,"/v1/chat/completions",params)
    choice=result["choices"][0]
    text=choice["message"]["content"]
    require(isinstance(text,str),"non-string output")
    require(not choice["message"].get("reasoning_content") and "<think>" not in text,"Unexpected thinking output")
    usage=result["usage"]
    require(usage["prompt_tokens"]+usage["completion_tokens"]<PROTOCOL["ctx"],"Context exceeded")
    return dict(response=text,prompt_tokens=usage["prompt_tokens"],generated=usage["completion_tokens"],finish=choice["finish_reason"])
def probe(port):
    # Two solid-color test inputs. They do not come from the benchmark.
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    tests=[]
    for color in (b"\xff\0\0",b"\0\0\xff"):
        buf=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",224,224,8,2,0,0,0))
        buf+=chunk(b"IDAT",zlib.compress((b"\0"+color*224)*224))+chunk(b"IEND",b"")
        parts=[{"type":"text","text":"What color fills this image? Answer red or blue only."},part(buf,"png")]
        tests.append(call(port,parts,'root ::= "red" | "blue"',8))
    print("Vision test:",tests,flush=True)
    require([x["response"].strip().lower() for x in tests]==["red","blue"],"vision probe failed")
    return tests

@contextlib.contextmanager
def serve(binary,model,mm,log):
    env=os.environ.copy()
    if os.name=="nt":
        cuda=binary.parent/"cuda_v12"
        if (cuda/"ggml-cuda.dll").is_file():
            env["GGML_BACKEND_PATH"]=str(cuda/"ggml-cuda.dll")
            env["PATH"]=str(cuda)+os.pathsep+str(binary.parent)+os.pathsep+env["PATH"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    args=[str(binary),"-m",str(model),"--mmproj",str(mm),"--host","127.0.0.1","--port",str(port),
        "-np","1","-c",str(PROTOCOL["ctx"]),"-fa","on","--image-max-tokens",str(PROTOCOL["image_max_tokens"]),
        "--no-webui","--no-cache-prompt","--cache-ram","0","--jinja","--reasoning","off",
        "--chat-template-kwargs",'{"enable_thinking":false}',"--no-warmup","--fit","on","--fit-target","350"]
    with log.open("ab") as output:
        proc=subprocess.Popen(args,stdout=output,stderr=subprocess.STDOUT,env=env,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            for _ in range(240):
                if proc.poll() is not None:raise RuntimeError("Local engine exited, see "+str(log))
                try:
                    if request(port,"/health",timeout=2).get("status")=="ok":break
                except (OSError,RuntimeError,http.client.HTTPException):pass
                time.sleep(.5)
            else:raise RuntimeError("Local model did not start")
            yield port
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=12)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
def run(a,size,rows,info):
    weight_hash,vision_hash=MODELS[size]
    model=(a.model or a.blobs/("sha256-"+weight_hash)).resolve()
    mm=(a.projectors/("mmproj-"+size+"-F16.gguf")).resolve()
    limit=time.monotonic()+900
    while not mm.is_file() and a.wait and time.monotonic()<limit:time.sleep(10)
    print(stamp(),size,"checking weights",flush=True)
    require(sha(model)==weight_hash and sha(mm)==vision_hash,"Model or projector hash mismatch")
    folder=a.out/size
    folder.mkdir(exist_ok=True,parents=True)
    freeze=folder/"run.json"
    meta=dict(model_id="qwen3.5:"+size,run_id="k12-r01",split="test",model_sha256=weight_hash,mmproj_sha256=vision_hash,
        runner_sha256=sha(Path(__file__)),server_sha256=sha(a.server),protocol=PROTOCOL,**info)
    path=folder/"raw.jsonl"
    done=set()
    if freeze.is_file():
        existing=read(freeze)
        require({k:existing[k] for k in meta}==meta,"Changed configuration. Use a new run directory.")
    if path.is_file():
        require(freeze.exists(),"Missing frozen run")
        with path.open("rb+") as f:
            for line in f:
                if not line.endswith(b"\n"):
                    f.truncate(f.tell()-len(line));break
                x=json.loads(line)
                require(x["id"] not in done,"duplicate raw record")
                done.add(x["id"])
        require(done<={q["id"] for q in rows},"Unexpected ID")
    if len(done)==len(rows):
        if (folder/"complete.json").is_file():
            require(read(folder/"complete.json")["raw_sha256"]==sha(path),"Raw results changed")
        else:save(folder/"complete.json",dict(count=len(done),raw_sha256=sha(path),finished=stamp()))
        return
    with serve(a.server.resolve(),model,mm,folder/"server.log") as port:
        checks=probe(port)
        if a.probe:return
        if not freeze.exists():save(freeze,dict(meta,frozen_at=stamp(),vision_probe=checks,engine=subprocess.run([str(a.server),"--version"],capture_output=True,text=True).stderr.strip()[:280]))
        # Interleave subjects and types deterministically, independent of answer availability.
        ordered=sorted(rows,key=lambda q:hashlib.sha256(q["id"].encode()).digest())
        start=time.monotonic();initial=len(done)
        print(stamp(),size,"starting",initial,len(rows),flush=True)
        consecutive=0
        with path.open("ab") as f:
            for q in ordered:
                if q["id"] in done:continue
                content,grammar=message(a.blind,q)
                rec={"id":q["id"],"images":len(q["images"]),"started":stamp()}
                startq=time.monotonic()
                for trial in range(3):
                    rec["attempts"]=trial+1
                    try:
                        rec.update(call(port,content,grammar,PROTOCOL["max_tokens"][q["question_type"]]))
                        break
                    except (OSError,ValueError,RuntimeError,http.client.HTTPException,KeyError) as e:
                        rec.setdefault("errors",[]).append(str(e)[:400])
                        if trial<2:time.sleep(2+trial)
                if "response" not in rec:
                    consecutive+=1
                    if consecutive>=3:raise RuntimeError(str(rec["errors"]))
                else:consecutive=0
                rec["elapsed"]=round(time.monotonic()-startq,4)
                f.write((json.dumps(rec,ensure_ascii=False,separators=(",",":"))+"\n").encode())
                f.flush()
                done.add(q["id"])
                if len(done)%50==0 or len(done)==initial+1:
                    os.fsync(f.fileno())
                    progress=dict(time=stamp(),size=size,done=len(done),expected=len(rows),qps=round((len(done)-initial)/(time.monotonic()-start),3))
                    save(a.out/"progress.json",progress)
                    print(*progress.values(),flush=True)
    save(folder/"complete.json",dict(count=len(done),raw_sha256=sha(path),finished=stamp()))
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--blind",required=True,type=Path)
    ap.add_argument("--out",type=Path,default=Path("raw"))
    ap.add_argument("--sizes",nargs="+",choices=MODELS,default=["0.8b","2b","4b","9b"])
    ap.add_argument("--server",type=Path)
    ap.add_argument("--blobs",type=Path)
    ap.add_argument("--projectors",type=Path)
    ap.add_argument("--model",type=Path)
    ap.add_argument("--probe",action="store_true")
    ap.add_argument("--check",action="store_true")
    ap.add_argument("--wait",action="store_true")
    a=ap.parse_args()
    rows,info=verify(a.blind)
    if a.check:return
    require(a.server and a.projectors and (a.blobs or (a.model and len(a.sizes)==1)),"Provide server, projectors, and blobs or one model.")
    for size in a.sizes:run(a,size,rows,info)
if __name__=="__main__":main()
