import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('editorial',Path(__file__).parents[1]/'scripts/tournament_editorial.py');e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)

def game(ident,p1,p2,winner):
 return dict(fixture=dict(id=ident,p1=p1,p2=p2,stage='league'),evidence=dict(result=dict(winner=winner,rounds=['P1','P2','P2'] if winner=='P2' else ['P2','P1','P1']),models={'P1':{'median_seconds':4,'valid':100,'decisions':100},'P2':{'median_seconds':8,'valid':100,'decisions':100}},story_candidates=[]))

def test_split_pair_does_not_become_model_sweep():
 r=e.build([game('first','a','b','P2'),game('swap','b','a','P2')]);k=[x['kind'] for x in r['stories']]
 assert 'split the swapped pairing' in k and 'same seat won both swapped games' in k
 assert 'swept both seat orders' not in k and r['champion'] is None

def test_same_model_wins_both_seats():
 r=e.build([game('first','a','b','P2'),game('swap','b','a','P1')])
 sweep=[x for x in r['stories'] if x['kind']=='swept both seat orders']
 assert len(sweep)==1 and sweep[0]['model']=='b'
 assert not any(x['kind']=='same seat won both swapped games' for x in r['stories'])

def test_empty_report_does_not_invent_stories():
 r=e.build([]);assert r['verified_games']==0 and r['stories']==[] and r['champion'] is None

def test_draw_is_not_called_a_lost_round():
 g=game('draw-first','a','b','P2');g['evidence']['result']['rounds']=[None,'P2','P2']
 assert not any(x['kind']=='lost round one, won the game' for x in e.build([g])['stories'])

def test_protocol_failures_do_not_become_a_speed_story():
 g=game('broken','a','b','P2');g['evidence']['models']['P1']['valid']=80
 assert not any(x['kind']=='faster responder lost this game' for x in e.build([g])['stories'])
