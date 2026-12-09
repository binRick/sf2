"""Locally stored SF2 league, deterministic fixtures, isolated players and resumable exports."""
import argparse,asyncio,fcntl,hashlib,itertools,json,os,shlex,shutil,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'scripts'))
WORK=ROOT/'renders/tournament-20261206'
# The original SSD share is unreachable; the canonical store, tapes and renders now live locally.
SSD=WORK/'store'
UUID='C655A2F6-DC3D-41CE-B259-CD107B54BCA2'
from tournament_cache import inventory,select
from gpu_lease import lease
from tournament_qualification import identity as qualification_identity, valid as qualification_valid
GPU_FD=None
CACHE=WORK/'model-cache'
ROSTER=json.loads((ROOT/'tournament/roster.json').read_text())
MODELS={m['id']:m for m in ROSTER['models']}
ACCOUNTS=['sf2claude','sf2chatgpt']

def run(args,**kw):return subprocess.run([str(x) for x in args],check=True,stdin=subprocess.DEVNULL,**kw)
def remote(cmd,**kw):return run(['ssh','-o','BatchMode=yes','mini',cmd],**kw)
def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(data,indent=2)+'\n');tmp.replace(path)
def status(phase,**kw):
    d=dict(phase=phase,time=time.time(),**kw);write(WORK/'STATUS.json',d);print(json.dumps(d),flush=True)
def guard():
    if not (SSD/'models').is_dir():raise RuntimeError('Local tournament model store missing')
    memory_guard()
def memory_guard(minimum=35):
    # An overnight run on 2026-12-09 hit a watchdog panic under memory pressure; wait for headroom.
    while True:
        out=subprocess.run(['memory_pressure'],capture_output=True,text=True).stdout
        free=int(out.rsplit('free percentage:',1)[1].split('%')[0])
        if free>=minimum:return
        status('waiting for system memory headroom',free_percent=free,minimum=minimum);time.sleep(60)
def native(user,code,data=b''):
    return subprocess.check_output(['sudo','-n','-u',user,'-H','/usr/bin/python3','-c',code],input=data,cwd='/Users/Shared')
def player_dir(user,model):return f'/Users/{user}/tournaments/{ROSTER["id"]}/{model}/player'
def fixtures(ids):
    # Circle rounds give every entrant one pairing per round; each pair swaps seats immediately.
    slots=list(ids);out=[]
    assert len(slots)%2==0 and len(set(slots))==len(slots)
    for r in range(len(slots)-1):
        for pair in range(len(slots)//2):
            a,b=slots[pair],slots[-pair-1]
            for leg,(p1,p2) in enumerate([(a,b),(b,a)],1):
                out.append(dict(id=f'league-r{r+1:02d}-p{pair+1}-l{leg}',p1=p1,p2=p2,stage='league'))
        slots=[slots[0],slots[-1],*slots[1:-1]]
    return out

def prepare():
    guard();WORK.mkdir(parents=True,exist_ok=True)
    if (WORK/'FREEZE.json').exists():raise RuntimeError('Already prepared; frozen files must be preserved')
    source=WORK/'source'
    for folder in ['referee','replay','screen']:shutil.copytree(ROOT/folder,source/folder,ignore=shutil.ignore_patterns('__pycache__'))
    source_hash={str(p.relative_to(source)):hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob('*') if p.is_file()}
    player_hash={}
    for user in ACCOUNTS:
        for ident,m in MODELS.items():
            files={'player.py':(ROOT/'tournament/player.py').read_text(),'prompt.txt':(ROOT/'tournament/prompt.txt').read_text(),
                   'settings.json':json.dumps({**m,'endpoint':ROSTER['endpoint']}),
                   'run':f'#!/bin/sh\ncd "$(dirname "$0")" || exit 1\nexec /Users/{user}/workspace/.venv/bin/python -B player.py\n'}
            native(user,"""import json,pathlib,sys
m=json.load(sys.stdin);p=pathlib.Path(m['folder']);p.mkdir(parents=True,exist_ok=True)
for n,t in m['files'].items():
 q=p/n
 if q.exists():raise SystemExit('Refusing existing player '+str(q))
 q.write_text(t);q.chmod(0o555 if n=='run' else 0o444)
""",json.dumps(dict(folder=player_dir(user,ident),files=files)).encode())
            player_hash[user+'/'+ident]={n:hashlib.sha256(v.encode()).hexdigest() for n,v in files.items()}
    write(WORK/'fixtures.json',fixtures(list(MODELS)))
    write(WORK/'FREEZE.json',dict(roster=ROSTER,source=source_hash,players=player_hash))
    status('prepared; awaiting eight installed models and genuine preflights')

def config(p1,p2,remote_host=False):
    asset='/tmp/sf2-validation-20261205' if remote_host else '/Users/Shared/sf2-assets'
    rom=asset+'/rom.zip' if remote_host else asset+'/Street Fighter II Turbo (V1.0) (E) [!].zip'
    core=asset+'/cores/snes9x_libretro.dylib' if remote_host else asset+'/snes9x_libretro.dylib'
    cfg=f'''[rom]
path = {json.dumps(rom)}
sha1 = "a05554ed1c93911c47312107d95a7fdddc123ff3"
[core]
path = {json.dumps(core)}
sha1 = "47fae4d34f91098d202aefc4daa208e578ced86f"
[rules]
frames_per_decision = 12
answer_timeout_s = 60
down_after_failures = 10
say_max_chars = 200
[dirs]
states = "states"
start_states = {json.dumps(asset+'/states')}
tapes = {json.dumps(str(SSD/'tapes'))}
renders = {json.dumps(str(SSD/'output'))}
shots = "/Users/Shared/sf2-shots"
'''
    for key,user,ident in zip(['claude','chatgpt'],ACCOUNTS,[p1,p2]):
        m=MODELS[ident]
        cfg+=f'''[players.{key}]
ai = {json.dumps(m['label'])}
model = {json.dumps(m['model'])}
effort = "facts only"
dir = {json.dumps(player_dir(user,ident))}
run_as = {json.dumps(user)}
'''
    return cfg+'''[screen]
host = "127.0.0.1"
port = 8798
[video]
width = 1920
height = 1080
'''

def profile(f):
    dest=WORK/'profiles'/f['id']
    if not dest.exists():
        shutil.copytree(WORK/'source',dest)
        (dest/'sf2.toml').write_text(config(f['p1'],f['p2']))
    freeze=json.loads((WORK/'FREEZE.json').read_text())
    if freeze['roster']!=ROSTER:raise RuntimeError('Roster differs from frozen tournament')
    for user,ident in zip(ACCOUNTS,[f['p1'],f['p2']]):
        expected_hashes=freeze['players'][user+'/'+ident]
        code='import pathlib,json,hashlib; p=pathlib.Path('+repr(player_dir(user,ident))+'); print(json.dumps({n:hashlib.sha256((p/n).read_bytes()).hexdigest() for n in '+repr(list(expected_hashes))+'}))'
        actual=json.loads(native(user,code))
        if actual!=expected_hashes:raise RuntimeError('Native player changed '+user+'/'+ident)
    expected=config(f['p1'],f['p2'])
    if (dest/'sf2.toml').read_text()!=expected:raise RuntimeError('Fixture config changed')
    freeze=json.loads((WORK/'FREEZE.json').read_text())
    for n,h in freeze['source'].items():
        if hashlib.sha256((dest/n).read_bytes()).hexdigest()!=h:raise RuntimeError('Referee source changed '+n)
    return dest

def warm(ident,user):
    # Empty-prompt load only, outside the decision deadline. No game observations or strategy.
    status('loading model before timed play',model=MODELS[ident]['model'])
    payload={'model':MODELS[ident]['model'],'stream':False,'keep_alive':'30m','options':{'num_ctx':2048}}
    code='import urllib.request,json; req=urllib.request.Request('+repr(ROSTER['endpoint']+'/api/generate')+',data='+repr(json.dumps(payload).encode())+',headers={"Content-Type":"application/json"}); r=urllib.request.urlopen(req,timeout=1800); print(r.status); r.close()'
    if native(user,code).strip()!=b'200':raise RuntimeError('Model preload failed '+ident)

async def _preflight():
    from referee.config import load_config
    from referee.emulator import Emulator
    from referee.facts import read_facts,accepts_input
    from referee.menus import start_state_path
    from referee import protocol
    from referee.player import PlayerProcess,player_command,run_as_cleanup
    import urllib.request
    installed=inventory(SSD/'models',MODELS.values())

    with urllib.request.urlopen(ROSTER['endpoint']+'/api/version') as r:engine=json.load(r)
    write(WORK/'inference-provenance.json',dict(engine=engine,model_store=str(SSD/'models'),working_cache=str(CACHE),digest_kind='canonical manifest file SHA-256',observation=ROSTER['observation']))
    qualification=qualification_identity((WORK/'FREEZE.json').read_bytes(),engine)
    results=[]
    ids=list(MODELS)
    for a,b in zip(ids[::2],ids[1::2]):
        while True:
            installed=inventory(SSD/'models',MODELS.values())
            missing=[MODELS[k]['model'] for k in [a,b] if MODELS[k]['model'] not in installed]
            if not missing:break
            pull_pid=(SSD/'pulls.pid').read_text().strip()
            if not pull_pid.isdigit():raise RuntimeError('Invalid downloader PID')
            probe=subprocess.run(['ps','-p',pull_pid,'-o','command='],capture_output=True,text=True)
            if probe.returncode or 'pull_models.py' not in probe.stdout:raise RuntimeError('Missing qualification models after downloads ended: '+str(missing))
            status('waiting for qualification pair downloads',missing=missing,download_pid=int(pull_pid))
            time.sleep(30)
        f=dict(id='preflight-'+a+'-'+b,p1=a,p2=b);cfg=load_config(profile(f)/'sf2.toml')
        emu=Emulator(cfg)
        try:
            emu.load_state(start_state_path(cfg,'ryu','ken').read_bytes());facts=read_facts(emu.ram())
            while not accepts_input(facts.phase):emu.step([],[]);facts=read_facts(emu.ram())
            shot=Path('/Users/Shared/sf2-shots/tournament-preflight.png');shot.write_bytes(emu.frame_png())
        finally:emu.close()
        select(SSD/'models',CACHE,[MODELS[a]['model'],MODELS[b]['model']],MODELS.values(),ROSTER['endpoint'],status)
        for ident,user in zip([a,b],ACCOUNTS):warm(ident,user)
        players=[]
        try:
            for key,side,char in [('claude','P1','ryu'),('chatgpt','P2','ken')]:
                info=cfg.players[key];cmd,cwd=player_command(str(info.dir),cfg)
                p=PlayerProcess(info.ai,side,cmd,cwd,WORK/(info.ai.replace(' ','-')+'-preflight.log'),cleanup=run_as_cleanup(info.run_as))
                await p.start(protocol.hello(info.ai,side,char,cfg));players.append((p,side,char,info))
            answers=await asyncio.gather(*(p.ask(protocol.decide(1,'preflight',1,1,1,side,char,shot,facts),60) for p,side,char,info in players))
            for (p,side,char,info),answer in zip(players,answers):
                result=dict(qualification=qualification,model=info.model,status=answer.status,seconds=answer.seconds,error=answer.error,digest=installed[info.model]['digest'])
                results.append(result);write(WORK/'preflight.json',results);print(json.dumps(result),flush=True)
                if answer.status!='ok':raise RuntimeError('Model preflight failed '+info.model)
        finally:
            for p,*_ in players:await p.stop()
    write(WORK/'preflight.json',results)

def export(f,tape):
    # Verify and render locally from the frozen fixture profile.
    dest=profile(f);py=str(ROOT/'.venv/bin/python')
    env={**os.environ,'TMPDIR':str(SSD/'tmp'),'PYTHONPATH':str(dest)}
    log=WORK/'logs'/(f['id']+'-export.log')
    for d in ['stories','output','tmp']:(SSD/d).mkdir(parents=True,exist_ok=True)
    with log.open('ab') as out:
        story=dest/'tournament_stories.py'
        story.write_text((ROOT/'scripts/tournament_stories.py').read_text().replace('Path(__file__).resolve().parents[1]','Path(__file__).resolve().parent'))
        run([py,story,tape,'--config','sf2.toml','--out',SSD/'stories'/(f['id']+'.json')],cwd=dest,env=env,stdout=out,stderr=subprocess.STDOUT)
        run([py,'-m','replay','render',tape,'--out',SSD/'output'/(f['id']+'.mp4')],cwd=dest,env=env,stdout=out,stderr=subprocess.STDOUT)
    write(WORK/'exports'/(f['id']+'.json'),dict(fixture=f,tape=str(tape),video=str(SSD/'output'/(f['id']+'.mp4')),verified=True))

def standings():
    table={k:dict(id=k,wins=0,losses=0,draws=0,round_diff=0,games=0) for k in MODELS}
    for f in json.loads((WORK/'fixtures.json').read_text()):
        result=SSD/'tapes'/f['id']/'practice-1/result.json'
        if not result.exists():continue
        r=json.loads(result.read_text())
        if r['status']!='complete':continue
        for side,key,other in [('P1',f['p1'],'P2'),('P2',f['p2'],'P1')]:
            row=table[key];row['games']+=1;row['wins']+=r['winner']==side
            row['losses']+=r['winner']==other;row['draws']+=r['winner'] is None
            row['round_diff']+=r['rounds'].count(side)-r['rounds'].count(other)
    ranked=sorted(table.values(),key=lambda x:(-(x['wins']+.5*x['draws']),-x['round_diff'],x['id']))
    write(WORK/'standings.json',ranked);return ranked

def _play(f):
    guard();dest=profile(f);match=SSD/'tapes'/f['id'];result=match/'practice-1/result.json'
    if result.exists() and json.loads(result.read_text())['status']=='complete':pass
    elif (match/'match.json').exists() and os.environ.get('SF2_RESUME_APPROVED')==f['id']:
        # Richard approved resuming this interrupted game; the referee continues its own tape.
        select(SSD/'models',CACHE,[MODELS[f['p1']]['model'],MODELS[f['p2']]['model']],MODELS.values(),ROSTER['endpoint'],status)
        for ident,user in zip([f['p1'],f['p2']],ACCOUNTS):warm(ident,user)
        status('recording (resumed)',fixture=f)
        with (WORK/'logs'/(f['id']+'.log')).open('ab') as log:
            p=subprocess.Popen([str(ROOT/'.venv/bin/python'),'-u','-m','referee','resume',str(match),'--screen','--port','8798'],cwd=dest,
                stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,pass_fds=(GPU_FD,))
            write(WORK/'current-process.json',dict(pid=p.pid,fixture=f))
            if p.wait():raise RuntimeError('Referee stopped; tape preserved '+f['id'])
    elif (match/'match.json').exists():raise RuntimeError('Paused game requires explicit reviewed resume: '+str(match))
    else:
        select(SSD/'models',CACHE,[MODELS[f['p1']]['model'],MODELS[f['p2']]['model']],MODELS.values(),ROSTER['endpoint'],status)
        for ident,user in zip([f['p1'],f['p2']],ACCOUNTS):warm(ident,user)
        status('recording',fixture=f)
        with (WORK/'logs'/(f['id']+'.log')).open('ab') as log:
            p=subprocess.Popen([str(ROOT/'.venv/bin/python'),'-u','-m','referee','practice',
                '--p1',player_dir(ACCOUNTS[0],f['p1']),'--p2',player_dir(ACCOUNTS[1],f['p2']),
                '--games','1','--out',str(match),'--screen','--port','8798'],cwd=dest,
                stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,pass_fds=(GPU_FD,))
            write(WORK/'current-process.json',dict(pid=p.pid,fixture=f))
            if p.wait():raise RuntimeError('Referee stopped; tape preserved '+f['id'])
    if not (WORK/'exports'/(f['id']+'.json')).exists():
        status('verifying and rendering',fixture=f);export(f,match/'practice-1')
    standings()
    return json.loads(result.read_text())

def unload_own_models():
    # This endpoint is the SF2-only service; never unload another task's server.
    import urllib.request
    with urllib.request.urlopen(ROSTER['endpoint']+'/api/ps',timeout=30) as r:
        loaded=json.load(r)['models']
    for model in loaded:
        req=urllib.request.Request(ROSTER['endpoint']+'/api/generate',
            data=json.dumps({'model':model['name'],'keep_alive':0}).encode(),
            headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=60) as r:r.read()

async def preflight():
    # Lease waiting precedes every timed player call.
    with lease():
        try:return await _preflight()
        finally:unload_own_models()

def play(f):
    global GPU_FD
    # Narration jobs create HOLD between games so voice generation never overlaps timed play.
    while (WORK/'HOLD').exists():status('held between games for narration',next_fixture=f);time.sleep(30)
    with lease() as fd:
        GPU_FD=fd
        try:return _play(f)
        finally:
            try:unload_own_models()
            finally:GPU_FD=None

def worker():
    guard();(WORK/'logs').mkdir(exist_ok=True);(WORK/'exports').mkdir(exist_ok=True)
    lock=(WORK/'worker.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    write(WORK/'worker-process.json',dict(pid=os.getpid()))
    subprocess.Popen(['/usr/bin/caffeinate','-i','-w',str(os.getpid())],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for d in ['tmp','output','tapes']:(SSD/d).mkdir(parents=True,exist_ok=True)
    import urllib.request
    with urllib.request.urlopen(ROSTER['endpoint']+'/api/version',timeout=15) as response:engine=json.load(response)
    qualification=qualification_identity((WORK/'FREEZE.json').read_bytes(),engine)
    installed={n:m['digest'] for n,m in inventory(SSD/'models',MODELS.values()).items()}
    checks=json.loads((WORK/'preflight.json').read_text()) if (WORK/'preflight.json').exists() else []
    if not qualification_valid(checks,MODELS.values(),installed,qualification):asyncio.run(preflight())
    checks=json.loads((WORK/'preflight.json').read_text())
    if not qualification_valid(checks,MODELS.values(),installed,qualification):raise RuntimeError('Qualification does not match frozen field, engine and installed models')
    expected_fixtures=fixtures(list(MODELS))
    if json.loads((WORK/'fixtures.json').read_text())!=expected_fixtures:raise RuntimeError('Fixture schedule changed')
    for f in expected_fixtures:play(f)
    top=standings()[:4];winners=[]
    for stage,a,b in [('semi1',top[0]['id'],top[3]['id']),('semi2',top[1]['id'],top[2]['id'])]:
        winners.append(series(stage,a,b))
    champion=series('final',*winners)
    write(WORK/'champion.json',dict(champion=champion,qualification='this facts-only tournament and declared rules'))
    status('tournament complete; verified videos ready for story editing',champion=champion)

def wait_run():
    import urllib.request,urllib.error
    failures=0
    while True:
        guard()
        try:
            with urllib.request.urlopen(ROSTER['endpoint']+'/api/version',timeout=15) as response:response.read()
            installed=set(inventory(SSD/'models',MODELS.values()))
            failures=0
        except (urllib.error.URLError,TimeoutError):
            pid=int((WORK/'local-ollama.pid').read_text())
            process=subprocess.run(['ps','-p',str(pid),'-o','comm='],capture_output=True,text=True)
            failures+=1
            if process.returncode or 'ollama' not in process.stdout or failures>=10:raise
            status('waiting for live inference service startup',pid=pid,attempt=failures)
            time.sleep(30)
            continue
        missing=[m['model'] for m in MODELS.values() if m['model'] not in installed]
        if not missing or all(m['model'] in installed for m in list(MODELS.values())[:2]):return worker()
        # Only wait while the actual downloader process is confirmed alive.
        pull_pid=(SSD/'pulls.pid').read_text().strip()
        if not pull_pid.isdigit():raise RuntimeError('Invalid downloader PID')
        probe=subprocess.run(['ps','-p',pull_pid,'-o','command='],capture_output=True,text=True)
        if probe.returncode or 'pull_models.py' not in probe.stdout:
            raise RuntimeError('Downloads stopped with missing models: '+', '.join(missing))
        status('waiting for active model downloads',missing=missing,download_pid=int(pull_pid))
        time.sleep(30)

def series(stage,a,b):
    # First two games swap seats; the third seat draw is deterministic and declared before play.
    wins={a:0,b:0}
    coin=int(hashlib.sha256((ROSTER['id']+stage).encode()).hexdigest(),16)%2
    for n in range(1,6):
        pair=(a,b) if n%2 else (b,a)
        if n>=3 and coin:pair=pair[::-1]
        f=dict(id=f'{stage}-g{n}',p1=pair[0],p2=pair[1],stage=stage)
        write(WORK/'playoffs'/(f['id']+'.json'),f)
        r=play(f)
        if r['winner']:wins[f['p1'] if r['winner']=='P1' else f['p2']]+=1
        if max(wins.values())>=2:return max(wins,key=wins.get)
    raise RuntimeError('Playoff unresolved after five games; no invented winner')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['prepare','preflight','run','wait-run','standings']);a=ap.parse_args()
    try:
        if a.action=='prepare':prepare()
        elif a.action=='preflight':asyncio.run(preflight())
        elif a.action=='standings':print(json.dumps(standings(),indent=2))
        elif a.action=='wait-run':wait_run()
        else:worker()
    except Exception as e:
        status('stopped; recordings preserved',error=str(e));raise
