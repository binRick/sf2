"""Scripted menu paths from power-on to the round-1 intro of each match-up, and their start states."""
from pathlib import Path

from referee.config import Config
from referee.devtools import parse_script, run_script
from referee.emulator import Emulator

# Verified on the PAL European v1.0 ROM at the default three-star Turbo speed.
# P1 starts on Ryu, P2 on Ken. V.S. Battle uses equal default handicaps.
_TO_SELECT = "600:-|-;4:START|-;120:-|-;4:START|-;180:-|-;4:down|-;10:-|-;4:START|-;160:-|-"
_PICK = "4:LP|LP;240:-|-;4:START|START;100:-|-"
BOOT_SCRIPTS = {
    ("ryu", "ken"): _TO_SELECT + ";30:-|-;" + _PICK,
    ("ken", "ryu"): _TO_SELECT + ";4:down|up;26:-|-;" + _PICK,
}


def boot_to_fight(emu: Emulator, p1: str, p2: str) -> bytes:
    """Power on, play the menu script for this match-up and return the savestate in the round-1 intro."""
    script = parse_script(BOOT_SCRIPTS[p1, p2])
    emu.power_on()
    run_script(emu, script)
    return emu.save_state()


def start_state_path(cfg: Config, p1: str, p2: str) -> Path:
    """The official start state of a match-up, read only (sf2.toml [dirs] start_states)."""
    return cfg.start_states / f"start-{p1}-{p2}.state"


def boot_state_path(cfg: Config, p1: str, p2: str) -> Path:
    """Where `referee boot` writes a start state: this setup's own states folder ([dirs] states)."""
    return cfg.states_dir / f"start-{p1}-{p2}.state"


def available_matchups(cfg: Config) -> list[tuple[str, str]]:
    """The (P1, P2) character pairings that have a start state. Mirror matches have none."""
    return [m for m in BOOT_SCRIPTS if start_state_path(cfg, *m).exists()]
