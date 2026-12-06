import pytest
from referee.facts import DEFAULT_RAM_MAP, MAX_HEALTH, RAM_MAP_PATH, Phase, RamEntry, load_ram_map, read_facts


def ram_with(**values):
    ram = bytearray(0x20000)
    for name, value in values.items():
        e = DEFAULT_RAM_MAP[name]
        ram[e.offset:e.offset+e.width] = (value % (1 << (8*e.width))).to_bytes(e.width, 'little')
    return bytes(ram)


def test_entry_encodings():
    ram = bytes([0x99, 0, 0xfe, 0xff, 9, 0, 4, 0])
    assert RamEntry(0, 1, 'bcd').value(ram) == 99
    assert RamEntry(2, 2, signed=True).value(ram) == -2
    assert RamEntry(4, 2, 'digits', digits=2).value(ram) == 94


def test_fields_and_ko_sentinel():
    f = read_facts(ram_with(p1_health=176, p2_health=255, p1_x=205, p2_x=307,
                           p1_y=192, p2_y=124, p1_char=0, p2_char=4, timer=0x82, round_state=10))
    assert MAX_HEALTH == f.p1.health == 176 and f.p2.health == 0
    assert f.timer == 82 and f.phase == Phase.ROUND_OVER
    assert (f.p1.character, f.p2.character) == ('ryu', 'ken')
    assert (f.p1.x, f.p2.x, f.p2.y) == (205, 307, 124)


@pytest.mark.parametrize('state,rounds,phase', [(8,0,Phase.INTRO),(10,0,Phase.FIGHTING),
    (12,1,Phase.ROUND_OVER),(10,2,Phase.GAME_OVER),(18,1,Phase.GAME_OVER)])
def test_phase(state, rounds, phase):
    assert read_facts(ram_with(round_state=state, p1_rounds=rounds, p1_health=176, p2_health=176)).phase == phase


def test_missing_entry_refused(tmp_path):
    path = tmp_path/'map.toml'
    path.write_text(RAM_MAP_PATH.read_text().replace('[timer]', '[wrong]'))
    with pytest.raises(ValueError, match='timer'):
        load_ram_map(path)
