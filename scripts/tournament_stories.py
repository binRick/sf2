"""Verified replay evidence for human-edited tournament stories; never invents intent."""
import argparse,json,statistics,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from referee.config import load_config
from referee.emulator import Emulator
from referee.facts import read_facts
from referee.tape import TapeReader
from replay.rerun import rerun

def analyze(tape,cfg):
    reader=TapeReader(tape);records=reader.effective_records();result=json.loads((tape/'result.json').read_text())
    if result['status']!='complete':raise ValueError('No story evidence from incomplete game')
    decisions=[r for r in records if r['type']=='decision']
    model_stats={}
    for side in ['P1','P2']:
        answers=[r['answers'][side] for r in decisions]
        model_stats[side]=dict(model=reader.meta['seats'][side]['model'],decisions=len(answers),
            valid=sum(a['status']=='ok' for a in answers),
            median_seconds=statistics.median(a['seconds'] for a in answers))
    emu=Emulator(cfg);ends=[];prev=None;frames=0;max_deficit={'P1':0,'P2':0}
    try:
        for frame in rerun(tape,cfg,emu,with_states=False):
            frames+=1;facts=read_facts(emu.ram()).to_json()
            if facts['phase']=='fighting':
                max_deficit['P1']=max(max_deficit['P1'],facts['p2']['health']-facts['p1']['health'])
                max_deficit['P2']=max(max_deficit['P2'],facts['p1']['health']-facts['p2']['health'])
            if prev and prev['phase']=='fighting' and facts['phase']!='fighting':
                ends.append(dict(frame=frames,seconds=frames/emu.fps,facts=facts,
                    largest_observed_health_deficit=max_deficit.copy()))
                max_deficit={'P1':0,'P2':0}
            prev=facts
    finally:emu.close()
    aligned=len(ends)==len(result['rounds'])
    candidates=[]
    if aligned:
        for n,(event,winner) in enumerate(zip(ends,result['rounds']),1):
            event.update(round=n,winner=winner)
            if winner not in ['P1','P2']:continue
            health=event['facts'][winner.lower()]['health']
            deficit=event['largest_observed_health_deficit'][winner]
            if health<=20 or deficit>=50:
                candidates.append(dict(kind='low-health finish' if health<=20 else 'health-deficit comeback',
                    round=n,winner=winner,health=health,observed_deficit=deficit,
                    source_start=max(0,event['seconds']-22),source_end=event['seconds']+1,
                    evidence=event,review_required=True))
    return dict(tape=str(tape),frames_verified=frames,models=model_stats,result=result,
        round_events_aligned=aligned,round_ends=ends,story_candidates=candidates,
        caveats=['Facts-only league; separate from earlier screenshot exhibition',
                 'Model speech describes intended moves, not proof of tactics',
                 'Rendered footage and final spoken claims need review'])

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('tape',type=Path);a.add_argument('--out',type=Path,required=True);a.add_argument('--config',type=Path);args=a.parse_args()
    report=analyze(args.tape,load_config(args.config));args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'verified_frames':report['frames_verified'],'candidates':len(report['story_candidates'])}))
