"""Verify/render completed finals on mini, then assemble narrated deliverables.

Never controls players, changes tapes, resumes a paused match, or publishes anything.
"""
import argparse
import fcntl
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from referee.config import load_config
from referee.match import MatchState

SOURCE = '6859eb70c60bcb562c6a5e70ac47c379396c8a23'


def run(args, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, **kwargs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--match', type=Path, required=True)
    ap.add_argument('--host', default='mini')
    ap.add_argument('--remote-dir', default='sf2-production-20261206')
    ap.add_argument('--match-pid', type=int, help='stop waiting if this exact match process ends unexpectedly')
    a = ap.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', a.host):
        raise ValueError('Expected a plain SSH host alias')
    if not re.fullmatch(r'sf2-[A-Za-z0-9._-]+', a.remote_dir):
        raise ValueError('Expected a task-specific sf2- remote directory')
    match = a.match.resolve()
    cfg = load_config(ROOT/'renders/operator/sf2.toml')
    local = ROOT/'renders/production'
    local.mkdir(parents=True, exist_ok=True)
    lock_handle = (local/'WORKER.lock').open('w')
    try:
        fcntl.flock(lock_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('A production worker is already running')
    (local/'WORKER.pid').write_text(str(os.getpid())+'\n')
    def process_marker(pid):
        p = subprocess.run(['ps', '-p', str(pid), '-o', 'lstart=,args='], capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else ''
    match_marker = process_marker(a.match_pid) if a.match_pid else None
    status_path = local/'STATUS.json'

    def status(phase, **fields):
        pending = status_path.with_suffix('.tmp')
        pending.write_text(json.dumps({'phase': phase, 'time': time.time(), **fields}, indent=2)+'\n')
        pending.replace(status_path)
        print(phase, fields, flush=True)

    def remote(args, **kwargs):
        command = 'cd '+shlex.quote(a.remote_dir)+' && '+shlex.join([str(x) for x in args])
        kwargs.setdefault('stdin', subprocess.DEVNULL)
        return run(['ssh', a.host, command], **kwargs)

    uv = ['env', 'PATH=/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin',
          '/opt/homebrew/bin/uv', 'run', '--python', '3.12']
    stage = local/'remote-source'
    stage.mkdir(exist_ok=True)
    names = subprocess.check_output(['git', '-C', str(ROOT), 'ls-tree', '-r', '--name-only', SOURCE], text=True).splitlines()
    for name in names:
        if not (name.startswith(('referee/', 'replay/', 'screen/')) or name in ('pyproject.toml', 'uv.lock', '.python-version')):
            continue
        p = stage/name; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(subprocess.check_output(['git', '-C', str(ROOT), 'show', SOURCE+':'+name]))
    text = (ROOT/'sf2.toml').read_text()
    text = text.replace('~/Downloads/Street Fighter II Turbo (V1.0) (E) [!].zip', '/tmp/sf2-validation-20261205/rom.zip')
    text = text.replace('cores/snes9x_libretro.dylib', '/tmp/sf2-validation-20261205/cores/snes9x_libretro.dylib')
    text = text.replace('start_states = "states"', 'start_states = "/tmp/sf2-validation-20261205/states"')
    (stage/'sf2.toml').write_text(text)
    shutil.copy2(ROOT/'scripts/mix_production.py', stage/'mix_production.py')
    tools = stage/'tools'; tools.mkdir(exist_ok=True)
    skill = Path.home()/'.claude/skills/mixing-glitch-free-voiceovers'
    for name in ('check_audio.py', 'vo_tails.py'):
        shutil.copy2(skill/name, tools/name)
    run(['ssh', a.host, 'mkdir -p '+shlex.quote(a.remote_dir)+' && chmod 700 '+shlex.quote(a.remote_dir)])
    run(['rsync', '-a', str(stage)+'/', a.host+':'+a.remote_dir+'/'])
    try:
        remote([*uv, 'python', '-m', 'referee', 'doctor'])
    except Exception as e:
        status('export setup stopped; match unaffected', error=str(e))
        raise
    remote(['mkdir', '-p', 'tapes', 'output/raw'])
    done = set()
    if (local/'rendered-games.json').exists():
        done = set(json.loads((local/'rendered-games.json').read_text()))
    try:
        while True:
            state = MatchState.load(cfg, match)
            for game in state.games:
                if game['status'] != 'complete' or game['game_id'] in done:
                    continue
                name = game['game_id']
                if not re.fullmatch(r'(set\d+-game\d+|decider(?:-\d+)?)', name):
                    raise ValueError('Unexpected game identifier: '+name)
                status('verifying and rendering', game=name)
                run(['rsync', '-a', str(match/name)+'/', a.host+':'+a.remote_dir+'/tapes/'+name+'/'])
                remote([*uv, 'python', '-m', 'replay', 'verify', 'tapes/'+name])
                remote([*uv, 'python', '-m', 'replay', 'render', 'tapes/'+name,
                        '--out', 'output/raw/'+name+'.mp4'])
                done.add(name)
                (local/'rendered-games.json').write_text(json.dumps(sorted(done)))
            state = MatchState.load(cfg, match)
            if any(g['status']=='complete' and g['game_id'] not in done for g in state.games):
                continue
            active = bool(a.match_pid and match_marker and process_marker(a.match_pid) == match_marker)
            # The referee retains the previous paused match entry until the
            # resumed game finishes. Its live process is authoritative meanwhile.
            if state.paused() and not active:
                status('match paused; no complete-match export', pause=state.paused())
                return 2
            if state._plan_next() is None:
                break
            if a.match_pid and not active:
                status('match process ended before completion; awaiting resume', match_pid=a.match_pid)
                return 2
            status('waiting for completed games', rendered=sorted(done))
            time.sleep(30)
        winner = state._set_winner(3) or state._set_winner(1)
        if winner not in ('claude', 'chatgpt'):
            raise RuntimeError('Completed match has no recognized winner')
        label = 'Claude' if winner == 'claude' else 'Chat G P T'
        voice = local/'voice'
        job = voice/'outro-job.json'
        job.write_text(json.dumps({'lines': [[str(voice/'n03_outro.mp3'), label+' wins the match.']]}))
        status('generating winner narration', winner=winner)
        run([ROOT/'.venv/bin/python', '-c', 'import sys; print(sys.version)'])
        run(['/opt/homebrew/bin/uv', 'run', Path.home()/'.claude/skills/mortal-kombat-announcer-voice/mk_voice.py',
             'speak', job], cwd=ROOT)
        run(['rsync', '-a', str(voice)+'/', a.host+':'+a.remote_dir+'/voice/'])
        remote([*uv, '--with', 'soundfile', 'python', 'tools/vo_tails.py', 'check',
                'voice/n01_intro.mp3', 'voice/n02_rules.mp3', 'voice/s01_short.mp3', 'voice/n03_outro.mp3'])
        code = ("import mlx_whisper,json; r=mlx_whisper.transcribe('voice/n03_outro.mp3',"
                "path_or_hf_repo='/tmp/sf2-production-cache/whisper-small-mlx',language='en'); print(json.dumps(r['text']))")
        heard = remote([*uv, '--with', 'mlx-whisper', 'python', '-c', code], capture_output=True, text=True)
        transcript = json.loads(heard.stdout.strip().splitlines()[-1])
        canonical = re.sub('[^a-z]', '', transcript.lower()).replace('clawed', 'claude')
        expected = re.sub('[^a-z]', '', (label+' wins the match.').lower())
        if canonical != expected:
            raise RuntimeError('Winner narration transcript differs: '+transcript)
        score = state.score()
        game_list = []
        for g in state.games:
            if g['status'] != 'complete':
                continue
            game_list.append({'game_id': g['game_id'], 'video': 'output/raw/'+g['game_id']+'.mp4',
                              'label': 'SET '+str(g['set_no'])+' / GAME '+str(g['game_no']),
                              'p1': g['p1'], 'p2': g['p2'],
                              'outcome': (g['winner'].upper()+' WINS THIS GAME') if g.get('winner') else 'NO WINNER - REPLAYED'})
        metadata = json.loads((match/game_list[0]['game_id']/'meta.json').read_text())
        manifest = {'winner': winner, 'winner_label': winner.upper(),
                    'score_label': 'CLAUDE '+str(score['sets'][0])+' - '+str(score['sets'][1])+' CHATGPT',
                    'games': game_list, 'fps': metadata['fps']}
        (local/'production.json').write_text(json.dumps(manifest, indent=2))
        run(['rsync', '-a', str(local/'production.json'), a.host+':'+a.remote_dir+'/production.json'])
        status('assembling narrated video and shorts', winner=winner, games=len(game_list))
        remote([*uv, '--with', 'soundfile', 'python', 'mix_production.py', 'production.json'])
        report = remote(['cat', 'output/production-results.json'], capture_output=True, text=True)
        outputs = json.loads(report.stdout)
        for item in outputs:
            media = remote(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', item['file']],
                           capture_output=True, text=True)
            streams = json.loads(media.stdout)['streams']
            v = next(s for s in streams if s['codec_type']=='video')
            au = next(s for s in streams if s['codec_type']=='audio')
            if (v['width'], v['height']) != (item['width'], item['height']):
                raise RuntimeError('Unexpected export dimensions: '+item['file'])
            if int(v['nb_frames']) != item['frames']:
                raise RuntimeError('Export changed the expected frame count: '+item['file'])
            if abs(float(v['duration'])-float(au['duration'])) >= .06:
                raise RuntimeError('Export audio/video duration mismatch: '+item['file'])
            remote([*uv, '--with', 'soundfile', 'python', 'tools/check_audio.py', item['file'],
                    '--premix', item['premix']])
            remote(['ffmpeg', '-v', 'error', '-i', item['file'], '-fps_mode', 'passthrough',
                    '-enc_time_base:v', '1/60000', '-f', 'null', '-'])
        sizes = remote(['du', '-sk', 'output/final'], capture_output=True, text=True)
        need = int(sizes.stdout.split()[0])*1024
        if shutil.disk_usage(local).free < need+200*1024*1024:
            status('exports finished on mini; local space insufficient for copy', host=a.host,
                   directory=a.remote_dir+'/output/final', required_bytes=need)
            return 0
        target = local/'final'; target.mkdir(exist_ok=True)
        run(['rsync', '-a', a.host+':'+a.remote_dir+'/output/final/', str(target)+'/'])
        (local/'production-results.json').write_text(report.stdout)
        status('exports complete; awaiting human visual and listening review', files=[str(target/Path(x['file']).name) for x in outputs],
               winner=winner, outro_transcript=transcript, audio_checks='passed', decode_checks='passed')
        return 0
    except Exception as e:
        status('export stopped; artifacts preserved', error=str(e))
        raise


if __name__ == '__main__':
    raise SystemExit(main())
