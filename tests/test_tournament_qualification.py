from scripts.tournament_qualification import identity, valid

def test_engine_or_freeze_change_invalidates_evidence():
    proof=identity(b'freeze',{'version':'old'})
    checks=[{'model':'a','status':'ok','digest':'weights','qualification':proof}]
    args=([{'model':'a'}],{'a':'weights'})
    assert valid(checks,*args,proof)
    assert not valid(checks,*args,identity(b'freeze',{'version':'new'}))
    assert not valid(checks,*args,identity(b'changed',{'version':'old'}))
    assert not valid(checks,[{'model':'a'}],{'a':'different'},proof)
    assert not valid(checks*2,*args,proof)
    assert not valid([{k:v for k,v in checks[0].items() if k!='qualification'}],*args,proof)
