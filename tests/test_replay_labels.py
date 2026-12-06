from types import SimpleNamespace

from referee.config import load_config, PlayerInfo
from referee.game import _meta, GameSpec, Seat
from replay.rerun import _model


def test_recorded_display_identity_survives_replay(tmp_path):
    cfg = load_config()
    cfg.players['claude'] = PlayerInfo('SOL', 'gpt-6.2-sol', 'low', tmp_path)
    spec = GameSpec('exhibition', 1, 1, Seat('claude', str(tmp_path), 'ryu'),
                    Seat('dummy-p2', 'dummy:idle', 'ken'), tmp_path/'start', 'EXHIBITION', (0, 0))
    meta = _meta(spec, cfg, SimpleNamespace(fps=50, sample_rate=32040))
    reader = SimpleNamespace(meta=meta)
    model = _model(reader, cfg, [])
    assert model.state()['panels']['left']['ai'] == 'SOL'
    del meta['seats']['P1']['ai']
    assert _model(reader, cfg, []).state()['panels']['left']['ai'] == 'claude'
