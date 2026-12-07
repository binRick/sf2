import hashlib,importlib.util,json,sys
from pathlib import Path
from types import SimpleNamespace
import pytest
spec=importlib.util.spec_from_file_location('voice_cache',Path(__file__).parents[1]/'scripts/stage_voice_cache.py');s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)

def fixture_cache(tmp_path,monkeypatch,corrupt=False):
 home=tmp_path/'home';repo=home/'.cache/huggingface/hub/models--fixture';blob=repo/'blobs';blob.mkdir(parents=True)
 data=b'approved exact model';digest=hashlib.sha256(data).hexdigest();p=blob/digest;p.write_bytes(b'wrong model bytes' if corrupt else data)
 rev='a'*40;snap=repo/'snapshots'/rev;snap.mkdir(parents=True);(snap/'model.safetensors').symlink_to(p)
 (repo/'refs').mkdir();(repo/'refs/main').write_text(rev)
 work=tmp_path/'work';work.mkdir()
 monkeypatch.setattr(s,'upstream_sha',lambda *args:digest)
 monkeypatch.setattr(s,'WORK',work);monkeypatch.setattr(s,'REPOS',['models--fixture']);monkeypatch.setattr(s,'guard',lambda:None)
 monkeypatch.setattr(s.Path,'home',lambda:home);monkeypatch.setattr(s.shutil,'disk_usage',lambda p:SimpleNamespace(free=10**12))
 return p,work

def test_exact_model_is_materialized_without_changing_source(tmp_path,monkeypatch):
 source,work=fixture_cache(tmp_path,monkeypatch);original=source.read_bytes();s.main()
 proof=json.loads((work/'voice-hf-cache/verification.json').read_text())
 assert proof['phase']=='verified' and proof['files']==1
 target=work/'voice-hf-cache/hub/models--fixture/snapshots'/('a'*40)/'model.safetensors'
 assert target.read_bytes()==original and not target.is_symlink()
 assert source.read_bytes()==original

def test_mismatched_weight_digest_is_rejected(tmp_path,monkeypatch):
 fixture_cache(tmp_path,monkeypatch,True)
 with pytest.raises(RuntimeError,match='hash mismatch'):s.main()

def test_verified_partial_copy_is_reused(tmp_path,monkeypatch):
 source,work=fixture_cache(tmp_path,monkeypatch)
 dest=work/'voice-hf-cache/hub/models--fixture/snapshots'/('a'*40)/'model.safetensors.partial'
 dest.parent.mkdir(parents=True);dest.write_bytes(b'approved exact model')
 s.main()
 assert not dest.exists() and dest.with_suffix('').read_bytes()==b'approved exact model'
