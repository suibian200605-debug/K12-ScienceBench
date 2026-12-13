"""Prepare a blind 3,000-ID input from the repository, checking the v19 review page.
Only the scoring side retains labels, split membership, and evidence about missing fields.
"""
import argparse, collections, csv, hashlib, json, re, subprocess
from pathlib import Path
from PIL import Image
from io import BytesIO
def check(x,msg):
    if not x: raise ValueError(msg)
def sha(data):
    return hashlib.sha256(data).hexdigest()
def save(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    data=(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode()
    if path.exists():
        check(path.read_bytes()==data,"Different input already exists: "+str(path))
    else: path.write_bytes(data)
def lines(f):
    return [json.loads(line) for line in f.read_text("utf-8-sig").splitlines() if line.strip()]
def idx(items):
    result={r["meta_data"]["id"]:r for r in items}
    check(len(result)==len(items),"duplicate ID")
    return result
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--repo",type=Path,required=True)
    ap.add_argument("--v19",type=Path,required=True)
    ap.add_argument("--work",type=Path,required=True)
    a=ap.parse_args()
    ds=a.repo/"dataset"
    v=a.v19/"02-处理好的数据"
    fn=ds/"questions.jsonl"
    records=idx(lines(fn))
    check(records==idx(json.loads((ds/"questions.json").read_bytes())),"jsonl vs json")
    split=idx(lines(ds/"splits/template_valid.jsonl"))
    page=v/"review-data.js"
    js=json.loads(page.read_text("utf-8-sig").split("=",1)[1].strip().rstrip(";"))
    sections=("rows","layout_pending","blocked")
    reviewed=idx(sum((js[k] for k in sections),[]))
    section={x["meta_data"]["id"]:k for k in sections for x in js[k]}
    check(len(records)==3000 and records.keys()==reviewed.keys(),"v19 and repo IDs differ")
    check(idx(lines(v/"questions.jsonl")).keys()==idx(js["rows"]).keys(),"v19 export mismatch")
    check(len(split)==2403 and split.keys()<=records.keys(),"template_valid mismatch")
    for key,d in split.items():
        check(all(d[k]==records[key][k] for k in ("question","question_type","answers","choices","img_url","subject")),key)
    changes=collections.Counter()
    for uid,r in records.items():
        for k in ("question","subject","question_type","choices","answers","img_url"):
            if reviewed[uid][k]!=r[k]:changes[k]+=1
    check(not any(changes[k] for k in ("question","subject","question_type")),"unexpected v19 difference")
    audit={}
    with (a.repo/"docs"/"裁图纯净度复核.csv").open(encoding="utf-8-sig",newline="") as f:
        for row in csv.DictReader(f): audit[row["样本编号"]]=row["判定"]
    root=a.work/"blind"
    images=root/"figures"
    images.mkdir(parents=True,exist_ok=True)
    used=collections.Counter()
    blobs=set()
    fig_counts=collections.Counter()
    markdown=re.compile(r'!\[[^\]]*\]\(([^)]+)\)')
    def figure(rel,kind):
        rel=Path(rel)
        check(not rel.is_absolute() and ".." not in rel.parts and rel.parts[0]=="images",str(rel))
        check((kind=="stem" and rel.parts[1]=="figures") or (kind=="option" and (rel.parts[1]=="options" or rel.name.startswith("choice-"))),str(rel))
        p=ds/rel
        if p.is_file(): used["repo"]+=1
        else:
            check(kind=="option","Unexpected missing repo figure")
            p=v/rel
            used["v19_option"]+=1
        buf=p.read_bytes()
        h=sha(buf)
        with Image.open(BytesIO(buf)) as im:
            check(im.format in ("PNG","JPEG","WEBP"),str(p))
            ext={"PNG":"png","JPEG":"jpg","WEBP":"webp"}[im.format]
            im.verify()
        name=h+"."+ext
        if h not in blobs:
            dst=images/name
            if dst.exists():check(sha(dst.read_bytes())==h,name)
            else:dst.write_bytes(buf)
            blobs.add(h)
        if not rel.stem.endswith(h):used["filename_differs_from_sha"]+=1
        return name
    blind=[];keys=[];image_counts=collections.Counter()
    for key,r in records.items():
        subject=r["subject"]
        kind=r["question_type"] or "untyped"
        meta=r["meta_data"]
        stem=meta.get("img_urls") or []
        check((stem or [None])[0]==r["img_url"] and "![" not in r["question"],key)
        imgs=[figure(p,"stem") for p in stem]
        choices={}
        def ref(m):
            imgs.append(figure(m.group(1),"option"))
            return "〔见图"+str(len(imgs))+"〕"
        for k,txt in r["choices"].items():
            choices[k]=markdown.sub(ref,txt)
            check("![" not in choices[k] and "images/" not in choices[k],key)
        check(r["question"].strip() and "<|im_" not in r["question"],key)
        type_name="图文" if imgs else "纯文字"
        image_counts[len(imgs)]+=1
        category=("题干和选项图" if len(imgs)>len(stem) else "仅题干图") if stem else ("仅选项图" if imgs else "无图")
        fig_counts[category]+=1
        blind.append(dict(id=key,question_type=kind,question=r["question"],choices=choices,stem_count=len(stem),images=imgs))
        if key not in split:
            if kind=="untyped":reason="unknown_type"
            elif not r["answers"]:reason="no_key"
            elif not r["choices"] and kind.endswith("_choice"):reason="missing_choices"
            else:reason="invalid_source"
        elif kind=="short_answer":reason="manual_review"
        else:reason=None
        if reason is None:
            check(r["answers"] and kind in ("single_choice","multiple_choice","fill_blank"),key)
            if kind.endswith("_choice"):
                check(set(r["answers"])<=set(choices) and len(set(r["answers"]))==len(r["answers"]),key)
        keys.append(dict(id=key,question_type=kind,subject=subject,stage=meta.get("stage") or "高中",
            answers=r["answers"],choice_keys=list(choices),modality=type_name,section=section[key],image_type=category,
            figure_review=audit.get(key,"独立配图" if imgs else "无图"),template_valid=key in split,reason=reason))
    summary={"commit":subprocess.check_output(["git","-C",str(a.repo),"rev-parse","HEAD"],text=True).strip(),
        "questions_sha256":sha(fn.read_bytes()),"valid_sha256":sha((ds/"splits/template_valid.jsonl").read_bytes()),
        "v19_source_sha256":sha(page.read_bytes()),"v19_groups":{k:len(js[k]) for k in sections},
        "v19_ids_equal":True,"v19_differences_repository_canonical":dict(changes),
        "count":len(blind),"template_valid":len(split),"files":dict(used),"unique_images":len(blobs),
        "images_per_item":dict(image_counts),"image_groups":dict(fig_counts),"all_missing_gold":sum(not k["answers"] for k in keys),
        "groups":{f:dict(collections.Counter(str(z[f] or "auto") for z in keys))for f in ("reason","stage","subject","question_type","modality","figure_review")}}
    save(root/"questions.json",blind)
    save(a.work/"grading"/"gold.json",keys)
    summary["blind_sha256"]=sha((root/"questions.json").read_bytes())
    summary["key_sha256"]=sha((a.work/"grading"/"gold.json").read_bytes())
    save(root/"input.json",{"count":len(blind),"blind_sha256":summary["blind_sha256"],"unique_images":len(blobs)})
    save(a.work/"audit.json",summary)
    print(json.dumps(summary,ensure_ascii=False))
if __name__=="__main__":main()
