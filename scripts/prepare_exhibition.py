"""Stage an isolated, symmetric Sol/Astra exhibition without changing finals.

Only copies public adapter source and a new common prompt. Subscription credentials
are transferred privately between the operator and each designated SF2 account;
neither player's game history or original finals workspace is copied.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'renders/exhibitions/sol-astra-20261206'
PAIRS = [('claude', 'sf2claude', 'gpt-6.2-sol', 'SOL'),
         ('chatgpt', 'sf2chatgpt', 'gpt-6.2-astra', 'ASTRA')]


def account(user, code, data=b''):
    return subprocess.check_output(['sudo', '-n', '-u', user, '-H', '/usr/bin/python3', '-c', code],
                                   input=data, cwd='/Users/Shared')


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    os.chmod(DEST, 0o700)
    profile = DEST / 'operator'
    profile.mkdir(exist_ok=True)
    if (profile / 'RECORDING.pid').exists():
        raise SystemExit('Profile already used for recording; preserve its source')
    for folder in ('referee', 'replay', 'screen'):
        shutil.copytree(ROOT/folder, profile/folder, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__'))
    cfg = (ROOT/'renders/operator/sf2.toml').read_text()
    prompt = (ROOT/'video/exhibition-prompt.txt').read_text()
    manifest = {'purpose':'Sol versus Astra exhibition; original Claude finals preserved',
                'models':{}, 'common_prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest()}
    # Use the existing OpenAI login, without printing or placing it in the staging directory.
    auth = account('sf2chatgpt', "from pathlib import Path;import sys;sys.stdout.buffer.write((Path.home()/'.codex/auth.json').read_bytes())")
    for key, user, model, label in PAIRS:
        native = f'/Users/{user}/exhibitions/sol-astra-20261206/player'
        files = {n:(ROOT/'players/chatgpt'/n).read_text()
                 for n in ('player.py','route.py','reply.schema.json','test_player.py','check_tools.py')}
        for name in ('route.py','test_player.py','check_tools.py'):
            files[name] = files[name].replace('gpt-6.2-astra', model)
        catalog = json.loads((ROOT/'players/chatgpt/catalog.json').read_text())
        catalog['models'][0].update(slug=model, display_name=model)
        files['catalog.json'] = json.dumps(catalog, indent=2)+'\n'
        files['prompt.txt'] = prompt
        files['run'] = ('#!/bin/sh\ncd "$(dirname "$0")" || exit 1\n'
                        'export CODEX_HOME="$HOME/.sf2-exhibition-codex"\n'
                        f'exec /Users/{user}/workspace/.venv/bin/python -B player.py\n')
        payload = json.dumps({'folder':native,'files':files}).encode()
        account(user, '''import json,sys,pathlib,hashlib
m=json.load(sys.stdin);p=pathlib.Path(m['folder']);p.mkdir(parents=True,exist_ok=True)
for n,t in m['files'].items():
 q=p/n
 if q.exists() and q.read_text()!=t:raise SystemExit('Refusing to overwrite staged variant '+n)
 q.write_text(t);q.chmod(0o555 if n=='run' else 0o444)
print('Staged '+str(p))
''', payload)
        account(user, '''import pathlib,sys
p=pathlib.Path.home()/'.sf2-exhibition-codex';p.mkdir(mode=0o700,exist_ok=True)
q=p/'auth.json'
if not q.exists():q.write_bytes(sys.stdin.buffer.read());q.chmod(0o600)
''', auth)
        cfg = cfg.replace(f'/Users/{user}/workspace/players/{key}', native)
        if key == 'claude':
            cfg = cfg.replace('ai = "CLAUDE"', 'ai = "SOL"').replace('model = "claude-opus-5-5"',f'model = "{model}"')
        else:
            cfg = cfg.replace('ai = "CHATGPT"', 'ai = "ASTRA"')
        manifest['models'][key] = {'account':user,'model':model,'label':label,'effort':'low','folder':native,
                                 'files':{n:hashlib.sha256(t.encode()).hexdigest() for n,t in files.items()}}
    cfg = cfg.replace('port = 8778', 'port = 8788')
    (profile/'sf2.toml').write_text(cfg)
    manifest['source'] = {str(p.relative_to(profile)):hashlib.sha256(p.read_bytes()).hexdigest()
                          for folder in ('referee','replay','screen') for p in (profile/folder).rglob('*') if p.is_file()}
    (DEST/'FREEZE.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Staged symmetric exhibition; no finals files changed.')


if __name__ == '__main__':
    main()
