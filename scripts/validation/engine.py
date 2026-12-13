from pathlib import Path
import contextlib, socket, http.client, json, os, sys, time, subprocess

def request(port,route,body=None,timeout=300):
    with contextlib.closing(http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)) as conn:
        conn.request("GET" if body is None else "POST",route,None if body is None else json.dumps(body,ensure_ascii=False).encode("utf8"),headers={"Content-Type":"application/json"})
        response=conn.getresponse()
        data=json.loads(response.read())
        if response.status>=400: raise RuntimeError("HTTP "+str(response.status)+" "+str(data.get("error",{}))[:130])
        return data
def launch_args(binary,model,port,slots,budget):
    return [str(binary),"-m",str(model),"--host","127.0.0.1","--port",str(port),
        "-np",str(slots),"-c",str(2048*slots),"-fa","on","--no-webui","--no-cache-prompt","--cache-ram","0",
        "--jinja","--reasoning","on" if budget else "off","--reasoning-format","deepseek",
        "--reasoning-budget",str(budget),"--chat-template-kwargs",json.dumps(dict(enable_thinking=bool(budget))),
        "--no-warmup","--fit","on","--fit-target","320"]
@contextlib.contextmanager
def serve(binary,model,slots,budget,log):
    env=os.environ.copy()
    cuda=binary.parent/"cuda_v12"
    if os.name=="nt" and (cuda/"ggml-cuda.dll").is_file():
        env["GGML_BACKEND_PATH"]=str(cuda/"ggml-cuda.dll")
        env["PATH"]=str(cuda)+os.pathsep+str(binary.parent)+os.pathsep+env["PATH"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    args=launch_args(binary,model,port,slots,budget)
    with log.open("ab") as output:
        proc=subprocess.Popen(args,env=env,stdout=output,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            for i in range(360):
                if proc.poll() is not None:raise RuntimeError("Engine stopped. See "+str(log))
                try:
                    if request(port,"/health",timeout=2).get("status")=="ok":break
                except (OSError,ValueError,RuntimeError,http.client.HTTPException):pass
                time.sleep(.5)
            else:raise RuntimeError("Engine timeout")
            yield port
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=15)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
def call(port,text,budget,limit,grammar=None,schema=None):
    body=dict(model="local",messages=[{"role":"user","content":text}],seed=42,temperature=0,cache_prompt=False,
              max_tokens=budget+limit,stream=False,chat_template_kwargs=dict(enable_thinking=bool(budget)))
    if grammar:body["grammar"]=grammar
    if schema:body["json_schema"]=schema
    obj=request(port,"/v1/chat/completions",body)
    c=obj["choices"][0]
    payload=c["message"]
    answer=payload.get("content")
    if answer is None:answer=""
    if not isinstance(answer,str) or '<think>' in answer or '</think>' in answer:
        raise RuntimeError("Unseparated channels")
    return dict(response=answer,finish=c["finish_reason"],prompt_tokens=obj["usage"]["prompt_tokens"],
        generated=obj["usage"]["completion_tokens"],thought_present=bool((payload.get("reasoning_content") or "").strip()))
