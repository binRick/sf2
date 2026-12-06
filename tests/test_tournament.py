import importlib.util
from pathlib import Path
spec=importlib.util.spec_from_file_location('league',Path(__file__).parents[1]/'scripts/tournament.py')
t=importlib.util.module_from_spec(spec);spec.loader.exec_module(t)

def test_every_pair_has_both_seats_and_all_entrants_play_each_round():
 ids=list(t.MODELS);games=t.fixtures(ids)
 assert len(games)==56 and len({g['id'] for g in games})==56
 assert {(g['p1'],g['p2']) for g in games}=={(a,b) for a in ids for b in ids if a!=b}
 for r in range(1,8):
  leg=[g for g in games if g['id'].startswith(f'league-r{r:02d}-') and g['id'].endswith('-l1')]
  assert sorted([g[s] for g in leg for s in ['p1','p2']])==sorted(ids)

def test_models_are_isolated_under_actual_sf2_accounts():
 import tomllib
 cfg=tomllib.loads(t.config('qwen3-4b','mistral-7b'))
 assert cfg['players']['claude']['run_as']=='sf2claude'
 assert cfg['players']['chatgpt']['run_as']=='sf2chatgpt'
 assert cfg['players']['claude']['dir'].startswith('/Users/sf2claude/tournaments/')
 assert cfg['players']['chatgpt']['dir'].startswith('/Users/sf2chatgpt/tournaments/')
 assert cfg['rules']['answer_timeout_s']==60
 assert '/tapes' in cfg['dirs']['tapes']
