import pytest
from referee.facts import MAX_HEALTH, Phase, read_facts
from tests.scenarios import FIGHT_READY, ROUND_WIN_P1, at, phase_trace

pytestmark = pytest.mark.rom


def test_start_and_swapped_characters(emu, start_ss, start_zs):
    for state, chars in [(start_ss, ('ryu','ken')), (start_zs, ('ken','ryu'))]:
        f = read_facts(at(emu,state,FIGHT_READY))
        assert f.p1.health == f.p2.health == MAX_HEALTH == 176
        assert (f.p1.character,f.p2.character) == chars
        assert f.p1.rounds_won == f.p2.rounds_won == 0
        assert f.p1.x < f.p2.x and f.timer == 99 and f.phase == Phase.FIGHTING


def test_intro_then_live(emu,start_ss):
    trace = phase_trace(emu,start_ss,FIGHT_READY)
    assert trace[0] == Phase.INTRO and trace[-1] == Phase.FIGHTING


def test_walk_and_jump(emu,start_ss):
    base = read_facts(at(emu,start_ss,FIGHT_READY))
    f = read_facts(at(emu,start_ss,FIGHT_READY+';10:right|left'))
    assert f.p1.x > base.p1.x and f.p2.x < base.p2.x
    f = read_facts(at(emu,start_ss,FIGHT_READY+';10:up|-'))
    assert f.p1.y < base.p1.y and f.p2.y == base.p2.y


def test_hits_and_clock(emu,start_ss):
    f = read_facts(at(emu,start_ss,FIGHT_READY+';40:right|-;3:HP|-;30:-|-'))
    assert f.p2.health < MAX_HEALTH and f.p1.health == MAX_HEALTH
    f = read_facts(at(emu,start_ss,FIGHT_READY+';180:-|-'))
    assert 90 < f.timer < 99


@pytest.mark.parametrize('side',['P1','P2'])
def test_ko_round_and_game(emu,start_ss,side):
    script=ROUND_WIN_P1
    if side=='P2':script=script.replace('right|-','-|left').replace('HP|-','-|HP')
    trace=phase_trace(emu,start_ss,FIGHT_READY+script)
    f=read_facts(emu.ram())
    assert getattr(f,side.lower()).rounds_won == 1
    assert Phase.ROUND_OVER in trace and Phase.GAME_OVER not in trace
    trace=phase_trace(emu,start_ss,FIGHT_READY+script+script+script)
    assert Phase.GAME_OVER in trace


def test_repeated_full_health_draws_follow_rom(emu,start_ss):
    emu.load_state(start_ss)
    trace, changes, previous = [], [], (0, 0)
    for _ in range(15000):
        emu.step([], [])
        f = read_facts(emu.ram())
        trace.append(f.phase)
        counts = (f.p1.rounds_won, f.p2.rounds_won)
        if counts != previous:
            changes.append((previous, counts))
            previous = counts
    assert Phase.GAME_OVER in trace
    first = trace.index(Phase.GAME_OVER)
    assert 14800 < first < 15000
    assert changes == [((0, 0), (1, 1))]  # both credits are visible in the very same emulated frame


def test_simultaneous_round_credits_have_no_arbitrary_winner():
    from referee.game import _Rounds
    rounds = _Rounds()
    rounds.see(1, 1)
    assert rounds.winner is None
    rounds.see(2, 2)
    assert rounds.winner is None


def test_unequal_health_timeout_credits_the_health_leader(emu, start_ss):
    f = read_facts(at(emu, start_ss, FIGHT_READY+';40:right|-;3:HP|-;3600:-|-'))
    assert f.p1.rounds_won == 1 and f.p2.rounds_won == 0


@pytest.mark.parametrize('attack', ['LP', 'MP', 'HP', 'LK', 'MK', 'HK'])
def test_each_attack_reaches_the_game(emu, start_ss, attack):
    f = read_facts(at(emu, start_ss, FIGHT_READY+f';40:right|-;3:{attack}|-;40:-|-'))
    assert f.p2.health < MAX_HEALTH and f.p1.health == MAX_HEALTH


@pytest.mark.parametrize('side,offset,direction', [('p1',0x530,'right'), ('p2',0x730,'left')])
def test_exact_zero_health_is_still_live_and_can_move(emu, start_ss, side, offset, direction):
    import ctypes
    from referee.libretro import MEMORY_SYSTEM_RAM
    at(emu, start_ss, FIGHT_READY)
    ptr = emu._core._lib.retro_get_memory_data(MEMORY_SYSTEM_RAM)
    ctypes.memmove(ptr+offset, b'\x00', 1)  # controlled engine experiment, never used in a match
    before = getattr(read_facts(emu.ram()), side).x
    for _ in range(30):
        emu.step([direction] if side=='p1' else [], [direction] if side=='p2' else [])
    ram = emu.ram()
    f = read_facts(ram)
    assert ram[offset] == 0 and ram[0xc6] == 10
    assert f.phase == Phase.FIGHTING and getattr(f, side).health == 0
    assert getattr(f, side).x != before


def test_attack_strengths_match_the_six_physical_buttons(emu, start_ss):
    damage = {}
    for attack in ['LP', 'MP', 'HP', 'LK', 'MK', 'HK']:
        f = read_facts(at(emu, start_ss, FIGHT_READY+f';40:right|-;3:{attack}|-;40:-|-'))
        damage[attack] = MAX_HEALTH - f.p2.health
    assert damage == {'LP':6, 'MP':23, 'HP':31, 'LK':13, 'MK':23, 'HK':36}


@pytest.mark.parametrize('tied', [False, True])
@pytest.mark.parametrize('leader', ['P1','P2'])
def test_draws_after_ko_rounds_end_without_a_false_two_round_winner(emu, start_ss, tied, leader):
    mirrored = ROUND_WIN_P1.replace('right|-','-|left').replace('HP|-','-|HP')
    first, second = (ROUND_WIN_P1,mirrored) if leader=='P1' else (mirrored,ROUND_WIN_P1)
    script = FIGHT_READY+first+(second if tied else '')
    f = read_facts(at(emu,start_ss,script))
    initial = (1,1) if tied else ((1,0) if leader=='P1' else (0,1))
    assert (f.p1.rounds_won,f.p2.rounds_won) == initial
    changes, previous = [], (f.p1.rounds_won,f.p2.rounds_won)
    for _ in range(15000):
        emu.step([], [])
        f = read_facts(emu.ram())
        counts = (f.p1.rounds_won,f.p2.rounds_won)
        if counts != previous:
            changes.append((previous, counts))
            previous = counts
        if f.phase == Phase.GAME_OVER:
            break
    assert f.phase == Phase.GAME_OVER and counts == (1, 1)
    assert changes == ([] if tied else [(initial, (1, 1))])
