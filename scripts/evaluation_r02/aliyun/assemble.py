"""Build a private DSW upload archive from the r02 blind package and an official Linux release."""
import argparse, hashlib, json, tarfile, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ASSET='llama-b12478-bin-ubuntu-cuda-12.8-x64.tar.gz'
DIGEST='c5919700352b7a6e95a4061820498bf4fe7955ea9adde933027cf351028b95da'
def check(ok,error):
    if not ok:raise ValueError(error)
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--blind-zip',type=Path,required=True)
    ap.add_argument('--runtime',type=Path,required=True)
    ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args()
    with a.runtime.open('rb')as f:check(hashlib.file_digest(f,'sha256').hexdigest()==DIGEST,'runtime digest')
    with tarfile.open(a.runtime,'r:gz')as f:license=f.extractfile('llama-b12478/LICENSE').read()
    a.out.mkdir(parents=True,exist_ok=True)
    dest=a.out/'K12-27B-DSW.zip'
    files={'launch.py':(HERE/'launch.py').read_bytes(),'DSW.md':(HERE/'DSW.md').read_bytes(),'LICENSE.llama.cpp':license}
    sums={ASSET:DIGEST}
    with zipfile.ZipFile(a.blind_zip)as original:
        info=json.loads(original.read('blind/input.json'))
        check(info['count']==3000 and info['unique_images']==1739,'expected 3000 questions and 1739 images')
        check(hashlib.sha256(original.read('blind/questions.json')).hexdigest()==info['blind_sha256']=='7664b8dec5ae74231143ecbb9e1b5efbe3ba5970c7450815859c8c9da20db997','input digest')
        expected={'blind/figures/'+name for q in json.loads(original.read('blind/questions.json'))for name in q['images']}
        expected.update(['blind/input.json','blind/questions.json','README.txt'])
        expected.update('scripts/evaluation/'+s for s in ['run.py','models.json','download_mmproj.py'])
        expected.update('scripts/validation/'+s for s in ['validate.py','engine.py'])
        expected.update('scripts/evaluation_r02/'+s for s in ['run_r02.py','long.json','server27.py'])
        check(set(original.namelist())==expected and len(original.namelist())==len(expected),'unexpected archive entry')
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=2)as z:
            for name,b in files.items():
                z.writestr(name,b)
                sums[name]=hashlib.sha256(b).hexdigest()
            z.write(a.runtime,ASSET,compress_type=zipfile.ZIP_STORED)
            for name in original.namelist():
                if name=='README.txt':continue
                b=original.read(name)
                if name.startswith('scripts/'):
                    check(b==(HERE.parents[2]/name).read_bytes(),'script mismatch '+name)
                    sums[name]=hashlib.sha256(b).hexdigest()
                if name.startswith('blind/figures/'):check(hashlib.sha256(b).hexdigest()==Path(name).stem,'figure mismatch')
                z.writestr(name,b)
            z.writestr('bundle.json',json.dumps(dict(input=info['blind_sha256'],sha256=sums),indent=2))
    with zipfile.ZipFile(dest)as z:check(not z.testzip(),'corrupt DSW archive')
    print(dest,dest.stat().st_size)
if __name__=='__main__':main()
