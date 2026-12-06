# SF2 Turbo PAL RAM verification

ROM: European v1.0, headerless SHA-1 `a05554ed1c93911c47312107d95a7fdddc123ff3`.
Core: Snes9x libretro arm64, SHA-1 `47fae4d34f91098d202aefc4daa208e578ced86f`.
All offsets below index the 128 KiB WRAM returned by libretro.

| Field | P1 | P2 | Evidence |
|---|---|---|---|
| Health | `0x530` | `0x730` | Full 176; fierce hits take 31; KO sentinel 255 is exposed as zero |
| Arena x | `0x507` | `0x707` | Little-endian 16-bit integer part; walks move 205→227→248 and 307→282→262 |
| Arena y | `0x50a` | `0x70a` | Signed 16-bit; standing 192, jumping 148 then 124 |
| Rounds | `0x5d0` | `0x7d0` | KO increments winner; repeated draws can increment both |
| Character | `0x5d1` | `0x7d1` | Ryu 0, Ken 4, checked in both character orders |

Clock: packed BCD byte `0x18f3`, 0x99→0x98→…→0x00.
Round state: byte `0xc6`, 6/8 intro, 10 live, 12/14/16 round result and transition, 18 bout ended.
A KO is round-over immediately when health becomes 255, before the state byte changes.
Two rounds end the game immediately, before another transition can reset the counters.
Unknown state bytes accept no input.

From the saved start, the first live frame is frame 129. Holding neither pad:
first timeout transitions to state 12 at frame 3465; second at 7218; third at 10972.
At frame 11165 the third draw increments both round counters to 1. The fourth timeout
ends the bout in state 18 at frame 14900, with both counters still 1. This is a no-winner
bout. Unequal-health timeouts and KOs follow the ROM's ordinary round counters.

`tests/test_facts_rom.py` reproduces menu-independent walks, jumps, hits, KOs in both
seats, and this full tied-timeout sequence. `tests/test_menus.py` checks deterministic
power-on scripts and the facts in both Ryu/Ken start states. Other ROM versions are refused.

## Exact zero is not a KO

The first independent audit identified that display normalization lost the distinction between zero and 255.
A controlled engine experiment writes zero to the health byte in the ordinary live start state, then holds
the affected fighter toward the opponent for thirty frames. The byte stays zero, round state stays 10,
and the fighter moves (P2 x 307→242 in the initial reproduction). Both seats now have ROM regression tests.
Phase detection uses the raw health range, so zero remains playable and the KO sentinel leaves fighting;
the public health value remains zero in both cases. This experiment modifies test WRAM only, never a match.

Additional natural ROM paths now check every frame's round counters: the untouched game credits both
players together from 0–0 to 1–1; after a P1 KO, later draws lift 1–0 to 1–1 and end the bout without a winner;
a P1 KO followed by a P2 KO and draws also ends 1–1. No transient two-round winner was observed.
The six buttons' damage from the same starting range is checked in increasing strength order for punches
and kicks, including exact damage (6/23/31 and 13/23/36). Both KO-leading seats are covered.

The boot script's untouched menu settings are also captured for review:
[three-star Turbo](media/setup-speed.png) and [equal attack handicaps](media/setup-handicap.png).
