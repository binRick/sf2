"""Materialize exact cached voice/ASR snapshots locally, preserving canonical SSD assets."""
import hashlib,json,re,shutil,sys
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

def main():
 guard();source=Path.home()/'.cache/huggingface/hub';target=WORK/'voice-hf-cache/hub';rows=[]
 for name in REPOS:
  repo=source/name;revision=(repo/'refs/main').read_text().strip()
  if not re.fullmatch('[a-f0-9]{40}',revision):raise RuntimeError('Invalid cached revision')
  snap=repo/'snapshots'/revision;out=target/name/'snapshots'/revision
  for p in sorted(snap.rglob('*')):
   if not p.is_file():continue
   rel=p.relative_to(snap);dest=out/rel;expected=p.resolve().name;size=p.stat().st_size
   if dest.is_file() and dest.stat().st_size==size and re.fullmatch('[a-f0-9]{64}',expected) and sha(dest)==expected:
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
    if copied!=size or sha(tmp)!=digest or (re.fullmatch('[a-f0-9]{64}',expected) and digest!=expected):raise RuntimeError('Voice cache hash mismatch '+str(rel))
    tmp.replace(dest)
   rows.append(dict(repo=name,revision=revision,file=str(rel),bytes=size,sha256=digest,source=str(p.resolve())))
  refs=target/name/'refs';refs.mkdir(parents=True,exist_ok=True);(refs/'main').write_text(revision)
 proof=dict(phase='verified',files=len(rows),bytes=sum(r['bytes'] for r in rows),files_sha256=rows)
 (WORK/'voice-hf-cache/verification.json').write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps({k:v for k,v in proof.items() if k!='files_sha256'}),flush=True)
if __name__=='__main__':main()
