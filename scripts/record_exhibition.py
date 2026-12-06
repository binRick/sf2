"""Record two seat-swapped exhibition games; verify and render each on mini.

Models run only under the two SF2 accounts via the prepared referee profile.
Pauses stop the series. Completed renders survive a later recording interruption.
"""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'renders/exhibitions/sol-astra-20261206'
REMOTE = 'sf2-sol-astra-20261206'
UV = ['env','PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin',
      '/opt/homebrew/bin/uv','run','--python','3.12']


def run(args, **kwargs):
    return subprocess.run([str(a) for a in args],check=True,stdin=subprocess.DEVNULL,**kwargs)


def remote(args, **kwargs):
    return run(['ssh','mini','cd '+shlex.quote(REMOTE)+' && '+shlex.join([str(a) for a in args])],**kwargs)


def status(phase, **fields):
    value = {'phase':phase,'time':time.time(),**fields}
    p=WORK/'STATUS.tmp';p.write_text(json.dumps(value,indent=2)+'\n');p.replace(WORK/'STATUS.json')
    print(json.dumps(value),flush=True)


def stage():
    profile = WORK/'operator'
    run(['ssh','mini','mkdir -p '+REMOTE+' && chmod 700 '+REMOTE])
    for folder in ('referee','replay','screen'):
        run(['rsync','-a','--exclude','__pycache__',str(profile/folder),'mini:'+REMOTE+'/'])
    for name in ('pyproject.toml','uv.lock','.python-version'):
        run(['scp',ROOT/name,'mini:'+REMOTE+'/'+name])
    cfg=(profile/'sf2.toml').read_text()
    cfg=cfg.replace('/Users/Shared/sf2-assets/Street Fighter II Turbo (V1.0) (E) [!].zip',
                    '/tmp/sf2-validation-20261205/rom.zip')
    cfg=cfg.replace('/Users/Shared/sf2-assets/snes9x_libretro.dylib',
                    '/tmp/sf2-validation-20261205/cores/snes9x_libretro.dylib')
    cfg=cfg.replace('/Users/Shared/sf2-assets/states','/tmp/sf2-validation-20261205/states')
    (WORK/'remote-sf2.toml').write_text(cfg)
    run(['scp',WORK/'remote-sf2.toml','mini:'+REMOTE+'/sf2.toml'])
    remote([*UV,'python','-m','referee','doctor'])
    remote(['mkdir','-p','tapes','output/raw'])


def render(tag, match):
    games = json.loads((match/'match.json').read_text())['games']
    if len(games)!=1 or games[0]['status']!='complete':
        raise RuntimeError('Refusing incomplete or unexpected exhibition game')
    source=match/games[0]['game_id']
    log=WORK/(tag+'-render.log')
    with log.open('ab') as out:
        run(['rsync','-a',str(source)+'/','mini:'+REMOTE+'/tapes/'+tag+'/'],stdout=out,stderr=subprocess.STDOUT)
        remote([*UV,'python','-m','replay','verify','tapes/'+tag],stdout=out,stderr=subprocess.STDOUT)
        remote([*UV,'python','-m','replay','render','tapes/'+tag,'--out','output/raw/'+tag+'.mp4'],
               stdout=out,stderr=subprocess.STDOUT)
    (WORK/(tag+'-rendered.json')).write_text(json.dumps({'game':tag,'remote_video':REMOTE+'/output/raw/'+tag+'.mp4'})+'\n')


def main():
    lock=(WORK/'recording.lock').open('w')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    profile=WORK/'operator'
    freeze=json.loads((WORK/'FREEZE.json').read_text())
    for name,expected in freeze['source'].items():
        if hashlib.sha256((profile/name).read_bytes()).hexdigest()!=expected:
            raise RuntimeError('Prepared referee source changed: '+name)
    checks=json.loads((WORK/'preflight.json').read_text())
    if {x['model'] for x in checks if x['status']=='ok'}!={'gpt-6.2-sol','gpt-6.2-astra'}:
        raise RuntimeError('Both genuine model preflights are required')
    (profile/'RECORDING.pid').write_text(str(os.getpid())+'\n')
    subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())],
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    status('checking rendering host')
    stage()
    native={key:p['folder'] for key,p in freeze['models'].items()}
    jobs=[('game1-sol-ryu',native['claude'],native['chatgpt']),
          ('game2-astra-ryu',native['chatgpt'],native['claude'])]
    with ThreadPoolExecutor(max_workers=1) as pool:
        exports=[]
        for tag,p1,p2 in jobs:
            match=profile/'tapes'/tag
            if (match/'match.json').exists():
                data=json.loads((match/'match.json').read_text())
                complete=len(data['games'])==1 and data['games'][0]['status']=='complete'
                if not complete:
                    status('paused; explicit resume required',game=tag,match=str(match));return 2
            else:
                cmd=[ROOT/'.venv/bin/python','-u','-m','referee','practice','--p1',p1,'--p2',p2,
                     '--games','1','--out',match,'--screen','--port','8788']
                with (WORK/(tag+'-recording.log')).open('ab') as out:
                    proc=subprocess.Popen([str(a) for a in cmd],cwd=profile,stdin=subprocess.DEVNULL,
                                           stdout=out,stderr=subprocess.STDOUT)
                    (WORK/'CURRENT_REFEREE.pid').write_text(str(proc.pid)+'\n')
                    status('recording',game=tag,referee_pid=proc.pid)
                    code=proc.wait()
                if code:
                    status('recording stopped; completed tapes preserved',game=tag,exit=code);return code
            if not (WORK/(tag+'-rendered.json')).exists():
                exports.append(pool.submit(render,tag,match))
        status('games complete; waiting for verified renders')
        for future in exports:
            future.result()
    status('verified replays ready for narrated production',remote=REMOTE+'/output/raw/')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        status('exhibition worker stopped',error=str(error))
        raise
