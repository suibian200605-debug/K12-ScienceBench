"""DeepSeek official endpoint. The key is supplied via environment or masked stdin."""
import getpass, json, os, re, sys, time, urllib.request, urllib.error
from pathlib import Path
HOST = "https://api.deepseek.com"
MODEL = "deepseek-flash"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

class ServiceError(RuntimeError):
    def __init__(self,status):
        self.status=status
        super().__init__("DeepSeek HTTP "+str(status))

def token():
    key=os.getenv("DEEPSEEK_API_KEY","").strip()
    if not key:
        if not sys.stdin.isatty():
            raise RuntimeError("Set DEEPSEEK_API_KEY or use a terminal with masked input")
        key=getpass.getpass("DeepSeek key (hidden): ").strip()
    if not re.fullmatch(r'sk-[A-Za-z0-9_-]{16,}',key):
        raise ValueError("Missing or malformed API key")
    return key

def request(key, path, data=None, timeout=180):
    if path not in ("/user/balance","/models","/chat/completions"):
        raise ValueError("unexpected endpoint")
    enc=json.dumps(data,ensure_ascii=False,separators=(",",":")).encode() if data else None
    req=urllib.request.Request(HOST+path, data=enc, headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raise ServiceError(exc.code) from None

def balance(key):
    data=request(key,'/user/balance',timeout=30)
    return [(x['currency'],float(x['total_balance'])) for x in data.get("balance_infos",[])]

if __name__=="__main__":
    k=token()
    print("balance",balance(k))
    print("models",[x["id"] for x in request(k,"/models",timeout=30)["data"]])

