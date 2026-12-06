import importlib.util,json
from pathlib import Path
import pytest
from referee.buttons import validate_reply
spec=importlib.util.spec_from_file_location('local_player',Path(__file__).parents[1]/'tournament/player.py')
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)

def reply(steps):return json.dumps(dict(decision=7,steps=steps,say='I will attack.'))
def test_exact_expansion():
 steps=[{'d':'D','a':[]},{'d':'DR','a':[]},{'d':'R','a':['HP']},*([{'d':'N','a':[]}]*3)]
 got=json.loads(p.wire_answer(reply(steps)))
 assert got['frames']==[['down']]*2+[['down','right']]*2+[['right','HP']]*2+[[]]*6
 assert validate_reply(got,7)[1] is None
@pytest.mark.parametrize('steps',[[{'d':'N','a':[]}]*5,[{'d':'N','a':[]}]*7,[{'d':'LR','a':[]}]*6,[{'d':'N','a':['cheat']}]*6])
def test_bad_answer_is_not_repaired(steps):
 raw=reply(steps)
 assert p.wire_answer(raw)==json.dumps(json.loads(raw))
 assert validate_reply(json.loads(p.wire_answer(raw)),7)[0] is None

def test_all_direction_codes_are_valid_controls():
 for direction in p.DIRECTIONS:
  got=json.loads(p.wire_answer(reply([{'d':direction,'a':['HP']}]*6)))
  assert validate_reply(got,7)[1] is None
