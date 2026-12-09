"""Bounded, checksum-verified working copy of two SSD models; originals stay on SSD."""
import hashlib,json,os,shutil,time,urllib.request
from pathlib import Path

MIN_FREE=3*1024**3
MAX_PAIR=12*1024**3

def inventory(store,models):
    out={}
    for m in models:
        family,tag=m['model'].split(':',1)
        p=store/'manifests/registry.ollama.ai/library'/family/tag
        if not p.is_file():continue
        data=p.read_bytes();manifest=json.loads(data)
        layers=[manifest['config'],*manifest['layers']]
        if not all((store/'blobs'/x['digest'].replace(':','-')).is_file() and
                   (store/'blobs'/x['digest'].replace(':','-')).stat().st_size==x['size'] for x in layers):continue
        upstream=next((x['digest'].split(':')[1] for x in layers if x['mediaType']=='application/vnd.docker.distribution.manifest.v2+json'),None)
        out[m['model']]={'name':m['model'],'digest':hashlib.sha256(data).hexdigest(),
            'digest_kind':'canonical manifest file SHA-256','upstream_digest':upstream,'manifest':manifest}
    return out

def hashfile(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(4*1024**2),b''):h.update(block)
    return h.hexdigest()

def select(store,cache,names,models,endpoint,status):
    entries=inventory(store,models)
    if any(n not in entries for n in names):raise RuntimeError('Pair models not fully installed on SSD')
    wanted={x['digest'].replace(':','-'):x for n in names for x in [entries[n]['manifest']['config'],*entries[n]['manifest']['layers']]}
    if sum(x['size'] for x in wanted.values())>MAX_PAIR:raise RuntimeError('Pair exceeds bounded cache capacity')
    cache.mkdir(parents=True,exist_ok=True)
    receipt=cache/'selection.json'
    previous=json.loads(receipt.read_text()) if receipt.exists() else {}
    if set(previous.get('names',[]))==set(names) and previous.get('manifests')=={n:entries[n]['digest'] for n in names}:
        manifests_ok=all((cache/'manifests/registry.ollama.ai/library'/n.replace(':','/')).is_file() and hashlib.sha256((cache/'manifests/registry.ollama.ai/library'/n.replace(':','/')).read_bytes()).hexdigest()==entries[n]['digest'] for n in names)
        if manifests_ok and all((cache/'blobs'/n).is_file() and hashfile(cache/'blobs'/n)==x['digest'].split(':')[1] for n,x in wanted.items()):return
    # Between games only: release this dedicated service's loaded models before cache eviction.
    with urllib.request.urlopen(endpoint+'/api/ps',timeout=30) as r:loaded=json.load(r)['models']
    for m in loaded:
        req=urllib.request.Request(endpoint+'/api/generate',data=json.dumps({'model':m['name'],'keep_alive':0}).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=60) as r:r.read()
    (cache/'blobs').mkdir(exist_ok=True)
    for p in (cache/'blobs').iterdir():
        if p.is_file() and p.name not in wanted:p.unlink()
    if (cache/'manifests').exists():shutil.rmtree(cache/'manifests')
    for name,layer in wanted.items():
        target=cache/'blobs'/name;expected=layer['digest'].split(':')[1]
        if target.is_file() and target.stat().st_size==layer['size'] and hashfile(target)==expected:continue
        if shutil.disk_usage(cache).free<layer['size']+MIN_FREE:raise RuntimeError('Insufficient safe working-cache space')
        source=store/'blobs'/name;temp=target.with_suffix('.partial');h=hashlib.sha256();copied=0;last=0
        if temp.exists():temp.unlink()
        try:
            # Same local volume: a hard link avoids duplicating weights; the checksum is still verified.
            os.link(source,temp)
            if hashfile(temp)!=expected:raise RuntimeError('Cache link checksum mismatch '+name)
            temp.replace(target);continue
        except OSError:pass
        status('copying verified model working cache',blob=name,bytes=0,total=layer['size'])
        with source.open('rb') as src,temp.open('wb') as dst:
            for block in iter(lambda:src.read(4*1024**2),b''):
                dst.write(block);h.update(block);copied+=len(block)
                if copied-last>=256*1024**2:
                    status('copying verified model working cache',blob=name,bytes=copied,total=layer['size']);last=copied
        if copied!=layer['size'] or h.hexdigest()!=expected:raise RuntimeError('Cache copy checksum mismatch '+name)
        temp.replace(target)
    for name in names:
        family,tag=name.split(':',1);rel=Path('manifests/registry.ollama.ai/library')/family/tag
        target=cache/rel;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((store/rel).read_bytes())
    receipt.write_text(json.dumps({'names':list(names),'manifests':{n:entries[n]['digest'] for n in names},'verified_at':time.time()},indent=2)+'\n')
    status('model working cache verified',models=list(names),bytes=sum(x['size'] for x in wanted.values()))
