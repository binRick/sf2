"""Materialize exact cached voice/ASR snapshots locally, preserving canonical SSD assets."""
import hashlib,json,re,shutil,sys,urllib.request,urllib.error,urllib.parse
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from tournament import guard
REPOS=['models--mlx-community--Qwen3-TTS-12Hz-1.7B-Base-bf16','models--mlx-community--whisper-small.en-mlx']
WORK=ROOT/'renders/tournament-20261206'

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4*1024**2),b''):h.update(b)
 return h.hexdigest()

def upstream_sha(repo,revision,relative):
 # Archive storage keys are not necessarily SHA-256. Use the pinned provider's
 # linked ETag for weight files, and measure all copied bytes independently.
 if Path(relative).suffix not in ['.safetensors','.npz','.bin']:return None
 repo_id=repo.removeprefix('models--').replace('--','/',1)
 url='https://huggingface.co/'+repo_id+'/resolve/'+revision+'/'+urllib.parse.quote(str(relative))
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*args,**kwargs):return None
 try:
  response=urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url,method='HEAD'),timeout=30)
  headers=response.headers;response.close()
 except urllib.error.HTTPError as e:
  if e.code not in [301,302,307,308]:raise
  headers=e.headers
 expected=headers.get('X-Linked-ETag',headers.get('ETag','')).strip('"')
 if not re.fullmatch('[a-f0-9]{64}',expected):raise RuntimeError('No pinned upstream weight SHA-256 for '+str(relative))
 return expected

def main():
 guard();source=Path.home()/'.cache/huggingface/hub';target=WORK/'voice-hf-cache/hub';rows=[]
 for name in REPOS:
  repo=source/name;revision=(repo/'refs/main').read_text().strip()
  if not re.fullmatch('[a-f0-9]{40}',revision):raise RuntimeError('Invalid cached revision')
  snap=repo/'snapshots'/revision;out=target/name/'snapshots'/revision
  for p in sorted(snap.rglob('*')):
   if not p.is_file():continue
   rel=p.relative_to(snap);dest=out/rel;expected=upstream_sha(name,revision,rel);size=p.stat().st_size
   partial=dest.with_suffix(dest.suffix+'.partial')
   if expected and not dest.exists() and partial.is_file() and partial.stat().st_size==size and sha(partial)==expected:partial.replace(dest)
   if dest.is_file() and dest.stat().st_size==size and expected and sha(dest)==expected:
    digest=expected
   else:
    if shutil.disk_usage(WORK).free<size+3*1024**3:raise RuntimeError('Insufficient safe voice working space')
    dest.parent.mkdir(parents=True,exist_ok=True);tmp=dest.with_suffix(dest.suffix+'.partial');h=hashlib.sha256();copied=0;last=0
    print(json.dumps(dict(phase='copying',repo=name,file=str(rel),bytes=0,total=size)),flush=True)
    with p.open('rb') as src,tmp.open('wb') as dst:
     for b in iter(lambda:src.read(4*1024**2),b''):
      dst.write(b);h.update(b);copied+=len(b)
      if copied-last>=256*1024**2:
       print(json.dumps(dict(phase='copying',repo=name,file=str(rel),bytes=copied,total=size)),flush=True);last=copied
    digest=h.hexdigest()
    if copied!=size or sha(tmp)!=digest or (expected is not None and digest!=expected):raise RuntimeError('Voice cache hash mismatch '+str(rel))
    tmp.replace(dest)
   rows.append(dict(repo=name,revision=revision,file=str(rel),bytes=size,sha256=digest,upstream_sha256=expected,source=str(p.resolve())))
  refs=target/name/'refs';refs.mkdir(parents=True,exist_ok=True);(refs/'main').write_text(revision)
 proof=dict(phase='verified',files=len(rows),bytes=sum(r['bytes'] for r in rows),files_sha256=rows)
 (WORK/'voice-hf-cache/verification.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps({k:v for k,v in proof.items() if k!='files_sha256'}),flush=True)
if __name__=='__main__':main()
