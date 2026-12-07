"""Bind qualification evidence to the frozen field and inference engine."""
import hashlib
import json


def identity(freeze_bytes, engine):
    return hashlib.sha256(freeze_bytes+b'\0'+json.dumps(engine,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def valid(checks, models, digests, qualification):
    names={m['model'] for m in models}
    return (len(checks)==len(names) and {c.get('model') for c in checks}==names
            and all(c.get('status')=='ok' and c.get('qualification')==qualification
                    and c.get('digest')==digests.get(c['model']) for c in checks))
