"""When a decision closes, and what a player going down before or after that moment does to it (RULES.md section 6).

Real player processes, timed on the monotonic clock; no emulator: only the asking of one decision is exercised."""
import asyncio
import json
import sys
import time
from pathlib import Path

from referee import game as game_mod
from referee import protocol
from referee.game import GameSpec, Seat
from referee.player import PlayerProcess

IDLE = 'json.dumps({"decision": n, "frames": [[]] * 12, "say": "Standing still."})'


def player(before: float = 0.0, after: float | None = None, reply: str = IDLE) -> list[str]:
    """A player that, for each decide, waits before seconds, prints reply, and then exits after seconds (if given)."""
    return [sys.executable, "-c", (
        "import json, sys, time\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if m['type'] != 'decide': continue\n"
        "    n = m['decision']\n"
        f"    time.sleep({before})\n"
        f"    print({reply}, flush=True)\n"
        + (f"    time.sleep({after}); sys.exit(0)\n" if after is not None else "")
    )]


async def game(cfg, tmp_path, p1: list[str], p2: list[str]):
    spec = GameSpec("t", 1, 1, Seat("a", "dummy:idle", "ryu"), Seat("b", "dummy:idle", "ken"), Path("x"),
                    "T", (0, 0))
    g = game_mod._Game(None, spec, cfg, tmp_path, None)
    g.players = {s: PlayerProcess(s, s, cmd, tmp_path, tmp_path / f"{s}.log") for s, cmd in (("P1", p1), ("P2", p2))}
    for s, p in g.players.items():
        await p.start(protocol.hello(s, s, "ryu", cfg), grace_s=0.2)
    return g


def messages() -> dict:
    return {s: {"type": "decide", "decision": 1} for s in ("P1", "P2")}


async def ask_with_a_busy_referee(g, busy_s: float):
    """Ask, then keep the event loop busy for busy_s (as a slow tape write would), so that every event is already
    over when the referee looks: only the recorded moments can decide."""
    task = asyncio.create_task(g._ask_both(messages()))
    await asyncio.sleep(0.05)
    time.sleep(busy_s)
    return await task


async def stop(g):
    await asyncio.gather(*(p.stop() for p in g.players.values()))


async def test_an_exit_after_the_close_keeps_the_decision(cfg, tmp_path):
    """P1 answers at once and exits 0.4 s later; P2 answers after 0.15 s. The decision closed at P2's answer, before
    P1's exit, so it stands, even though the referee only looks after both."""
    g = await game(cfg, tmp_path, player(after=0.4), player(before=0.15))
    try:
        answers, down = await ask_with_a_busy_referee(g, 0.8)
        assert down == {} and {a.status for a in answers.values()} == {"ok"}
        assert not g.players["P1"].alive and g.players["P1"].down_at > answers["P2"].received
    finally:
        await stop(g)


async def test_an_exit_before_the_close_voids_the_decision(cfg, tmp_path):
    """P1 answers at once and exits 0.1 s later; P2 answers after 0.5 s. P1 went down while the decision was open."""
    g = await game(cfg, tmp_path, player(after=0.1), player(before=0.5))
    try:
        answers, down = await ask_with_a_busy_referee(g, 0.9)
        assert set(down) == {"P1"} and ("exit" in down["P1"] or "stdout_closed" in down["P1"])
        assert answers["P1"].status == "ok"
    finally:
        await stop(g)


async def test_a_down_during_the_decision_pauses_at_once(cfg, tmp_path):
    """P1 answers and exits; P2 would answer only after 5 s. The referee does not wait for P2."""
    g = await game(cfg, tmp_path, player(after=0.05), player(before=5))
    try:
        t0 = time.monotonic()
        answers, down = await g._ask_both(messages())
        assert set(down) == {"P1"} and time.monotonic() - t0 < 2 and "P2" not in answers
    finally:
        await stop(g)


async def test_a_down_signal_pauses_at_once(cfg, tmp_path):
    g = await game(cfg, tmp_path, player(reply='json.dumps({"decision": n, "error": "usage_limit"})'),
                   player(before=5))
    try:
        t0 = time.monotonic()
        answers, down = await g._ask_both(messages())
        assert down == {"P1": "P1 down: usage_limit"} and time.monotonic() - t0 < 2
        assert answers["P1"].status == "down" and "P2" not in answers
    finally:
        await stop(g)


async def test_an_exit_after_the_other_side_s_deadline_keeps_the_decision(cfg, tmp_path):
    """P2 never answers in time (its deadline is 0.3 s); P1 answers at once and exits after 0.7 s. The decision
    closed at P2's deadline, so it stands, with P2 late."""
    import dataclasses

    fast = dataclasses.replace(cfg, answer_timeout_s=0.3)
    g = await game(fast, tmp_path, player(after=0.7), player(before=5))
    try:
        answers, down = await ask_with_a_busy_referee(g, 1.0)
        assert down == {} and answers["P1"].status == "ok" and answers["P2"].status == "late"
    finally:
        await stop(g)


async def test_an_exit_before_the_other_side_s_deadline_voids_it(cfg, tmp_path):
    import dataclasses

    fast = dataclasses.replace(cfg, answer_timeout_s=0.6)
    g = await game(fast, tmp_path, player(after=0.1), player(before=5))
    try:
        answers, down = await ask_with_a_busy_referee(g, 1.0)
        assert set(down) == {"P1"} and (answers.get("P2") is None or answers["P2"].status == "late")
    finally:
        await stop(g)


async def test_a_side_that_misses_its_deadline_and_then_exits_does_not_void_it(cfg, tmp_path):
    """P1 answers at once; P2 gives no reply by its deadline (0.3 s) and exits at about 0.45 s. The decision closed at
    P2's deadline, before its exit, so P1's move stands even though the referee only looks after both."""
    import dataclasses

    fast = dataclasses.replace(cfg, answer_timeout_s=0.3)
    g = await game(fast, tmp_path, player(), player(before=0.45, reply="sys.exit(0)"))
    try:
        answers, down = await ask_with_a_busy_referee(g, 1.0)
        assert down == {} and answers["P1"].status == "ok" and answers["P2"].status == "late"
    finally:
        await stop(g)


import pytest


@pytest.mark.parametrize('lost', ['P1', 'P2'])
async def test_stdout_closing_after_its_deadline_keeps_the_decision(cfg, tmp_path, lost):
    """EOF while the process stays alive must not let diagnostic exit-code waiting void a settled move."""
    import dataclasses
    fast = dataclasses.replace(cfg, answer_timeout_s=0.15)
    closes_stdout = player(before=0.22, reply="(__import__('os').close(1), __import__('time').sleep(30))")
    g = await game(fast, tmp_path, closes_stdout if lost == 'P1' else player(),
                   closes_stdout if lost == 'P2' else player())
    try:
        task = asyncio.create_task(g._ask_both(messages()))
        await asyncio.sleep(0.02)
        time.sleep(0.45)  # reader threads stamp the timely reply and post-deadline EOF before the loop resumes
        answers, down = await task
        other = 'P2' if lost == 'P1' else 'P1'
        assert down == {} and answers[other].status == 'ok'
        assert answers[lost].status == 'late'
        assert g.players[lost]._proc.returncode is None
        assert g.players[lost].down_at > answers[lost].dispatched + fast.answer_timeout_s
    finally:
        await stop(g)


@pytest.mark.parametrize('lost', ['P1','P2'])
@pytest.mark.parametrize('reader_delay', [0.02, 5.1])
async def test_exit_cannot_erase_a_reply_already_timestamped_by_the_reader(cfg, tmp_path, monkeypatch, lost, reader_delay):
    import threading
    from referee import player as player_mod
    received, release = threading.Event(), threading.Event()
    classify = player_mod._classify
    def delayed(raw, *, overlong):
        if threading.current_thread().name == lost+'-out' and not received.is_set():
            received.set()
            release.wait(8)
        return classify(raw, overlong=overlong)
    monkeypatch.setattr(player_mod, '_classify', delayed)
    exits = player(after=0.05)
    g = await game(cfg,tmp_path,exits if lost=='P1' else player(), exits if lost=='P2' else player())
    try:
        task = asyncio.create_task(g._ask_both(messages()))
        assert await asyncio.to_thread(received.wait, 1)
        limit = time.monotonic()+1
        while g.players[lost].down_at is None and time.monotonic()<limit:
            await asyncio.sleep(0.005)
        assert g.players[lost].down_at is not None
        await asyncio.sleep(reader_delay)
        release.set()
        answers, down = await task
        assert down == {} and all(a.status=='ok' for a in answers.values())
        assert answers[lost].received < g.players[lost].down_at
    finally:
        release.set()
        await stop(g)


@pytest.mark.parametrize('lost', ['P1','P2'])
@pytest.mark.parametrize('during_frames', [False,True])
async def test_tenth_failure_and_other_disconnect_reset_both_seats_on_resume(cfg, tmp_path, monkeypatch, lost, during_frames):
    import dataclasses
    from referee.facts import Facts,Fighter,Phase
    from referee.tape import TapeReader,TapeWriter
    f = Facts(99,Phase.FIGHTING,Fighter(176,205,192,0,'ryu'),Fighter(176,307,192,0,'ken'))
    close_now = tmp_path/'close-now'
    prefix_frames = 9*12
    class Counter:
        frame_count=0
        def frame_png(self):return b'png'
        def ram(self):return b''
        def step(self, a,b):
            self.frame_count+=1
            if during_frames and self.frame_count==prefix_frames+6:
                close_now.touch()
                limit=time.monotonic()+1
                queued=False
                while not queued and time.monotonic()<limit:
                    with g.players[lost]._inbox_lock:
                        queued=any(item[0]=='eof' for item in g.players[lost]._inbox)
                    if not queued:time.sleep(0.005)
                assert queued and not g.players[lost]._eof
            return 'frame'
        def save_state(self):return self.frame_count.to_bytes(4,'little')
        def load_state(self,data):self.frame_count=int.from_bytes(data,'little')
    fast = dataclasses.replace(cfg,answer_timeout_s=0.15)
    closes = player(before=0.22, reply="(__import__('os').close(1), __import__('time').sleep(30))")
    if during_frames:
        body = ('import os,sys,time,json\nfrom pathlib import Path\n'
                'for line in sys.stdin:\n'
                '    if json.loads(line).get("type") != "decide": continue\n'
                f'    while not Path({str(close_now)!r}).exists(): time.sleep(0.001)\n'
                '    os.close(1)\n    time.sleep(30)\n')
        closes=[sys.executable,'-c',body]
    broken = player(reply="json.dumps({'decision':n,'frames':[],'say':'Bad.'})")
    g = await game(fast,tmp_path,closes if lost=='P1' else broken,closes if lost=='P2' else broken)
    g.emu=Counter()
    g.tape=TapeWriter(tmp_path,{},start_state=b'\x00'*4)
    other='P2' if lost=='P1' else 'P1'
    for d in range(1,10):
        g.tape.write_state(d,(d*12).to_bytes(4,'little'))
        g.tape.append({'type':'decision','decision':d,'round':1,'frame_start':(d-1)*12,
                       'frame_hashes':['frame']*12,'facts':f.to_json(),'wall_asked':d*100,
                       'answers':{lost:{'status':'ok' if d<=5 else 'late'},other:{'status':'broken'}}})
    g.d=9
    g.round_no=1
    g.emu.frame_count=prefix_frames
    g.failures={lost:4,other:9}
    monkeypatch.setattr(game_mod,'read_facts',lambda ram:f)
    try:
        task=asyncio.create_task(g._decide(f))
        await asyncio.sleep(0.02)
        time.sleep(0.45)
        result=await task
        assert result.status=='paused' and result.paused_player=='P1,P2' and result.decisions==10
        assert g.emu.frame_count==prefix_frames+12
        decisions=[r for r in TapeReader(tmp_path).effective_records() if r['type']=='decision']
        assert decisions[-1]['answers'][lost]['status']=='late'
        resumed=game_mod._Game(Counter(),g.spec,fast,tmp_path,None)
        resumed._open_tape(True)
        assert resumed.failures=={'P1':0,'P2':0}
    finally:
        await stop(g)


@pytest.mark.parametrize('lost', ['P1','P2'])
@pytest.mark.parametrize('exit_callback_first', [False,True])
async def test_earlier_queued_eof_wins_over_a_later_exit_callback(cfg,tmp_path,lost,exit_callback_first):
    """Changing callback order cannot keep a move whose opponent replied after the earlier EOF."""
    from types import SimpleNamespace
    from referee.player import _classify
    loop=asyncio.get_running_loop()
    spec=GameSpec('t',1,1,Seat('a','dummy:idle','ryu'),Seat('b','dummy:idle','ken'),Path('x'),'T',(0,0))
    g=game_mod._Game(None,spec,cfg,tmp_path,None)
    async def write(message):pass
    for side in ('P1','P2'):
        p=PlayerProcess(side,side,[],tmp_path,tmp_path/f'{side}.log')
        p._loop=loop
        p._proc=SimpleNamespace(returncode=None)
        p._write=write
        g.players[side]=p
    task=asyncio.create_task(g._ask_both(messages()))
    while any(p.deadline is None for p in g.players.values()):await asyncio.sleep(0)
    earlier=time.monotonic()
    raw=json.dumps({'decision':1,'frames':[[]]*12,'say':'Ready.'}).encode()
    who=g.players[lost]
    other=g.players['P2' if lost=='P1' else 'P1']
    who._inbox.append(('line',*_classify(raw,overlong=False)[:3],1,earlier))
    who._inbox.append(('eof',earlier+0.001))
    other._inbox.append(('line',*_classify(raw,overlong=False)[:3],1,earlier+0.002))
    time.sleep(0.01)
    who._proc.returncode=0
    if exit_callback_first:
        await who._watch_exit()
    else:
        who.sync()
        await who._watch_exit()
    answers,down=await task
    assert set(down)=={lost}
    assert who.down_at==earlier+0.001 and who.down_cause=='stdout_closed'
    assert 'stdout_closed' in down[lost]


@pytest.mark.parametrize('lost', ['P1','P2'])
async def test_a_timely_first_reply_is_not_blocked_by_a_slow_duplicate(cfg,tmp_path,monkeypatch,lost):
    """The first reply closes a decision even if an irrelevant later line is still classifying at timeout."""
    import dataclasses,threading
    from referee import player as player_mod
    other='P2' if lost=='P1' else 'P1'
    captured,release=threading.Event(),threading.Event()
    classify=player_mod._classify
    def delayed(raw, *, overlong):
        if threading.current_thread().name==other+'-out' and b'Duplicate.' in raw:
            captured.set()
            release.wait(3)
        return classify(raw,overlong=overlong)
    monkeypatch.setattr(player_mod,'_classify',delayed)
    duplicate=[sys.executable,'-c',(
        'import json,sys,time\n'
        'for line in sys.stdin:\n'
        '    m=json.loads(line)\n'
        '    if m.get("type")=="bye": break\n'
        '    if m.get("type")!="decide": continue\n'
        '    time.sleep(0.1)\n'
        '    print(json.dumps({"decision":m["decision"],"frames":[[]]*12,"say":"Ready."}),flush=True)\n'
        '    time.sleep(0.2)\n'
        '    print(json.dumps({"decision":m["decision"],"frames":[[]]*12,"say":"Duplicate."}),flush=True)\n'
    )]
    exits=player(before=0.1,after=0.15)
    fast=dataclasses.replace(cfg,answer_timeout_s=0.5)
    g=await game(fast,tmp_path,exits if lost=='P1' else duplicate, exits if lost=='P2' else duplicate)
    try:
        task=asyncio.create_task(g._ask_both(messages()))
        await asyncio.sleep(0.02)
        time.sleep(0.65)
        assert captured.is_set()
        answers,down=await asyncio.wait_for(asyncio.shield(task),0.5)
        assert down=={} and all(a.status=='ok' for a in answers.values())
        assert max(a.received for a in answers.values()) < g.players[lost].down_at
        assert not release.is_set()
    finally:
        release.set()
        await stop(g)


@pytest.mark.parametrize('lost', ['P1','P2'])
@pytest.mark.parametrize('other_kind', ['eof','signal'])
async def test_void_pause_includes_a_second_down_during_diagnostic_grace(cfg,tmp_path,lost,other_kind):
    first=player(before=0.03,reply="(__import__('os').close(1), __import__('time').sleep(30))")
    if other_kind=='eof':
        second=player(before=0.12,reply="(__import__('os').close(1), __import__('time').sleep(30))")
    else:
        second=player(before=0.12,reply="json.dumps({'decision':n,'error':'usage_limit'})")
    g=await game(cfg,tmp_path,first if lost=='P1' else second,first if lost=='P2' else second)
    try:
        answers,down=await g._ask_both(messages())
        assert set(down)=={'P1','P2'}
        other='P2' if lost=='P1' else 'P1'
        if other_kind=='signal':
            assert answers[other].error=='usage_limit' and g.players[other].alive
        assert 'stdout_closed' in down[lost]
    finally:
        await stop(g)


@pytest.mark.parametrize('lost', ['P1','P2'])
async def test_eof_is_published_before_descriptor_cleanup(cfg,tmp_path,monkeypatch,lost):
    """Holding os.close after the empty read cannot move EOF after the opponent's later reply."""
    import os,threading
    from types import SimpleNamespace
    from referee import player as player_mod
    g=game_mod._Game(None,GameSpec('t',1,1,Seat('a','dummy:idle','ryu'),Seat('b','dummy:idle','ken'),Path('x'),'T',(0,0)),cfg,tmp_path,None)
    loop=asyncio.get_running_loop()
    fds,readers={},[]
    entered,release=threading.Event(),threading.Event()
    close=os.close
    def delayed_close(fd):
        if threading.current_thread().name==lost+'-reader':
            entered.set()
            release.wait(2)
        close(fd)
    monkeypatch.setattr(player_mod.os,'close',delayed_close)
    async def write(message):pass
    for side in ('P1','P2'):
        p=PlayerProcess(side,side,[],tmp_path,tmp_path/f'{side}.log')
        p._loop=loop;p._proc=SimpleNamespace(returncode=None);p._write=write
        g.players[side]=p
        r,w=os.pipe();fds[side]=w
        thread=threading.Thread(target=p._read_stdout,args=(r,),name=side+'-reader')
        thread.start();readers.append(thread)
    def send(side):
        os.write(fds[side],(json.dumps({'decision':1,'frames':[[]]*12,'say':'Ready.'})+'\n').encode())
    def queued(side,kind):
        limit=time.monotonic()+1
        while time.monotonic()<limit:
            with g.players[side]._inbox_lock:
                if any(item[0]==kind for item in g.players[side]._inbox):return
            time.sleep(0.001)
        raise AssertionError('reader did not queue '+kind)
    try:
        task=asyncio.create_task(g._ask_both(messages()))
        while any(p.deadline is None for p in g.players.values()):await asyncio.sleep(0)
        send(lost);queued(lost,'line')
        os.close(fds.pop(lost))
        assert entered.wait(1)
        other='P2' if lost=='P1' else 'P1'
        time.sleep(0.01)
        send(other);queued(other,'line')
        release.set()
        answers,down=await task
        assert set(down)=={lost}
        assert g.players[lost].down_at < answers[other].received
    finally:
        release.set()
        for fd in fds.values():close(fd)
        for thread in readers:thread.join(1)


@pytest.mark.parametrize('early', ['P1','P2'])
def test_pause_snapshot_includes_queued_eof_but_excludes_later_cleanup(cfg,tmp_path,early):
    from types import SimpleNamespace
    from referee.tape import TapeWriter,TapeReader
    spec=GameSpec('t',1,1,Seat('a','dummy:idle','ryu'),Seat('b','dummy:idle','ken'),Path('x'),'T',(0,0))
    g=game_mod._Game(None,spec,cfg,tmp_path,None)
    g.tape=TapeWriter(tmp_path,{})
    late='P2' if early=='P1' else 'P1'
    for side in ('P1','P2'):
        p=PlayerProcess(side,side,[],tmp_path,tmp_path/f'{side}.log')
        p._proc=SimpleNamespace(returncode=None)
        g.players[side]=p
    g.players[early]._inbox.append(('eof',time.monotonic()))
    first=g.players['P1']
    sync=first.sync
    def after_boundary():
        sync()
        time.sleep(0.002)
        g.players[late]._inbox.append(('eof',time.monotonic()))
    first.sync=after_boundary
    result=g._pause('stuck',None)
    assert result.paused_player==early
    pause=TapeReader(tmp_path)._raw_records()[-1]
    assert pause['at_decision'] == g.d
    assert g.players[early].down_at <= pause['observed_at']
    assert g.players[late].down_at is None or g.players[late].down_at > pause['observed_at']

@pytest.mark.parametrize('lost', ['P1','P2'])
async def test_explicit_down_classification_across_diagnostic_grace(cfg,tmp_path,monkeypatch,lost):
    import threading
    from referee import player as player_mod
    other='P2' if lost=='P1' else 'P1'
    received,release=threading.Event(),threading.Event()
    classify=player_mod._classify
    def delayed(raw,*,overlong):
        if threading.current_thread().name==other+'-out' and not received.is_set():
            received.set()
            release.wait(3)
        return classify(raw,overlong=overlong)
    monkeypatch.setattr(player_mod,'_classify',delayed)
    first=player(before=.03,reply="(__import__('os').close(1), __import__('time').sleep(30))")
    second=player(before=.12,reply="json.dumps({'decision':n,'error':'auth'})")
    g=await game(cfg,tmp_path,first if lost=='P1' else second,first if lost=='P2' else second)
    try:
        task=asyncio.create_task(g._ask_both(messages()))
        assert await asyncio.to_thread(received.wait,1)
        await asyncio.sleep(.45)
        assert not task.done()
        release.set()
        answers,down=await asyncio.wait_for(task,2)
        assert set(down)=={'P1','P2'}
        assert answers[other].error=='auth'
    finally:
        release.set()
        await stop(g)

@pytest.mark.parametrize('side',['P1','P2'])
def test_pause_preserves_settlement_boundary_for_later_eof(cfg,tmp_path,side):
    from types import SimpleNamespace
    from referee.tape import TapeWriter,TapeReader
    spec=GameSpec('t',1,1,Seat('a','dummy:idle','ryu'),Seat('b','dummy:idle','ken'),Path('x'),'T',(0,0))
    g=game_mod._Game(None,spec,cfg,tmp_path,None)
    g.tape=TapeWriter(tmp_path,{})
    boundary=time.monotonic()
    g._pending_pause_boundary=boundary
    p=PlayerProcess(side,side,[],tmp_path,tmp_path/f'{side}.log')
    p._proc=SimpleNamespace(returncode=None)
    g.players[side]=p
    p._inbox.append(('eof',boundary+.001))
    result=g._pause('stuck',None)
    assert result.paused_player is None
    assert TapeReader(tmp_path)._raw_records()[-1]['observed_at']==boundary
