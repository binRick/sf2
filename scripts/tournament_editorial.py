"""Find evidence-backed tournament story angles after completed replay verification."""
import argparse,collections,json,statistics
from pathlib import Path

def build(entries):
    pair_count=0
    stories=[];pairs=collections.defaultdict(list);latency=collections.defaultdict(list)
    for e in entries:
        f,r=e['fixture'],e['evidence'];outcome=r['result'];side=outcome['winner']
        winner=f['p1'] if side=='P1' else f['p2'] if side=='P2' else None
        if f['stage']=='league':pairs[tuple(sorted([f['p1'],f['p2']]))].append((e,winner))
        for seat in ['P1','P2']:
            latency[f['p1'] if seat=='P1' else f['p2']].append(r['models'][seat]['median_seconds'])
        for c in r['story_candidates']:
            stories.append(dict(kind=c['kind'],games=[f['id']],candidate=c,review_required=True))
        rounds=outcome['rounds']
        if winner and len(rounds)==3 and rounds[0]==('P2' if side=='P1' else 'P1') and rounds[-2:]==[side,side]:
            stories.append(dict(kind='lost round one, won the game',model=winner,games=[f['id']],rounds=rounds,review_required=True))
        if side in ['P1','P2']:
            other='P2' if side=='P1' else 'P1';a=r['models'][side]['median_seconds'];b=r['models'][other]['median_seconds']
            all_valid=all(r['models'][seat].get('valid')==r['models'][seat].get('decisions') and r['models'][seat].get('decisions',0)>0 for seat in ['P1','P2'])
            if all_valid and a>=1.25*b:
                stories.append(dict(kind='faster responder lost this game',winner=winner,games=[f['id']],winner_median_s=a,loser_median_s=b,
                    caveat='Recorded response timing, not evidence that speed caused the result',review_required=True))
    for pair,games in pairs.items():
        if len(games)!=2:continue
        a,b=games
        # Require the declared reverse seat order, not two arbitrary meetings.
        if a[0]['fixture']['p1']!=b[0]['fixture']['p2'] or a[0]['fixture']['p2']!=b[0]['fixture']['p1']:continue
        pair_count+=1
        ids=[x[0]['fixture']['id'] for x in games]
        if a[1] and a[1]==b[1]:
            stories.append(dict(kind='swept both seat orders',model=a[1],games=ids,review_required=True))
        elif a[1] and b[1]:
            sides=[x[0]['evidence']['result']['winner'] for x in games]
            stories.append(dict(kind='split the swapped pairing',models=list(pair),games=ids,review_required=True))
            if sides[0]==sides[1]:
                stories.append(dict(kind='same seat won both swapped games',seat=sides[0],models=list(pair),games=ids,
                    caveat='Seat and character are confounded in the fixed Ryu/P1 versus Ken/P2 setup',review_required=True))
    return dict(verified_games=len(entries),complete_swapped_pairings=pair_count,
        response_timing={k:{'games':len(v),'median_of_game_medians_s':statistics.median(v)} for k,v in latency.items()},
        stories=stories,publication_gate='Visually review footage and verify every spoken claim; no automatic upload',
        champion=None)

def load(work):
    entries=[]
    for p in sorted((work/'exports').glob('*.json')):
        receipt=json.loads(p.read_text())
        if receipt.get('verified') is not True:continue
        f=receipt['fixture'];tape=Path(receipt['tape']);story=tape.parents[2]/'stories'/(f['id']+'.json')
        if not story.exists():continue
        evidence=json.loads(story.read_text())
        if evidence['result']['status']!='complete' or evidence.get('frames_verified',0)<=0:continue
        if Path(evidence['tape']).resolve()!=tape.resolve():raise ValueError('Story/tape identity mismatch')
        entries.append(dict(fixture=f,evidence=evidence))
    return entries

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,default=Path(__file__).resolve().parents[1]/'renders/tournament-20261206');a=p.parse_args()
    report=build(load(a.work));out=a.work/'editorial-index.json';out.write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(verified_games=report['verified_games'],story_angles=len(report['stories']))))
