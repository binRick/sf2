"""Verified PAL SF2 Turbo input sequences and frame-by-frame helpers."""
from referee.devtools import parse_script, run_script
from referee.facts import read_facts

FIGHT_READY = '140:-|-'
# Approach, tap fierce, release; repeat to follow knockback. The complete sequence
# crosses one KO and its transition, ending during the next intro.
ROUND_WIN_P1 = ';' + ';'.join(['35:right|-;3:HP|-;42:-|-'] * 14)


def at(emu, state, script):
    emu.load_state(state)
    run_script(emu, parse_script(script))
    return emu.ram()


def phase_trace(emu, state, script):
    emu.load_state(state)
    phases = []
    run_script(emu, parse_script(script), lambda _: phases.append(read_facts(emu.ram()).phase))
    return phases
