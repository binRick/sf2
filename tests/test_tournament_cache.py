import importlib.util,json,hashlib,sys
from pathlib import Path
import pytest
spec=importlib.util.spec_from_file_location('cache',Path(__file__).parents[1]/'scripts/tournament_cache.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)

def setup_store(tmp):
 store=tmp/'store';blob=store/'blobs';blob.mkdir(parents=True)
 data=b'verified model bytes';digest=hashlib.sha256(data).hexdigest();(blob/('sha256-'+digest)).write_bytes(data)
 layer={'digest':'sha256:'+digest,'size':len(data),'mediaType':'application/vnd.ollama.image.model'}
 manifest={'config':layer,'layers':[layer]};p=store/'manifests/registry.ollama.ai/library/test/1b';p.parent.mkdir(parents=True);p.write_text(json.dumps(manifest))
 return store,digest
class Response:
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def read(self):return b'{"models":[]}'

def test_copies_and_verifies_only_working_data(tmp_path,monkeypatch):
 store,digest=setup_store(tmp_path);cache=tmp_path/'cache'
 monkeypatch.setattr(c.urllib.request,'urlopen',lambda *a,**k:Response())
 c.select(store,cache,['test:1b'],[{'model':'test:1b'}],'http://localhost',lambda *a,**k:None)
 assert c.hashfile(cache/'blobs'/('sha256-'+digest))==digest
 assert (store/'blobs'/('sha256-'+digest)).read_bytes()==b'verified model bytes'
 assert json.loads((cache/'selection.json').read_text())['names']==['test:1b']

def test_rejects_corrupt_source(tmp_path,monkeypatch):
 store,digest=setup_store(tmp_path);(store/'blobs'/('sha256-'+digest)).write_bytes(b'x'*20)
 # Keep the declared size equal, so content verification must catch the change.
 p=store/'manifests/registry.ollama.ai/library/test/1b';m=json.loads(p.read_text());m['config']['size']=20;m['layers'][0]['size']=20;p.write_text(json.dumps(m))
 monkeypatch.setattr(c.urllib.request,'urlopen',lambda *a,**k:Response())
 with pytest.raises(RuntimeError,match='checksum mismatch'):
  c.select(store,tmp_path/'cache',['test:1b'],[{'model':'test:1b'}],'http://localhost',lambda *a,**k:None)
