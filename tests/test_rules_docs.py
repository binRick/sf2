from pathlib import Path
from referee.buttons import GAME_BUTTONS
from referee.workspaces import render_brief


def test_sf2_contract():
    rules = Path('rules/RULES.md').read_text()
    for name in GAME_BUTTONS:
        assert f'`{name}`' in rules
    assert 'European v1.0' in rules and 'full health is 176' in rules
    assert 'Y = LP, X = MP, L = HP, B = LK, A = MK, R = HK' in rules
    for side in ('claude', 'chatgpt'):
        brief = render_brief(side)
        assert '{AI}' not in brief and 'Street Fighter II Turbo' in brief


REPO = Path(__file__).resolve().parents[1]

def test_setup_rewrites_mk_env_but_keeps_the_claude_token(tmp_path):
    import subprocess

    script = (REPO / "ops" / "setup-player-users.sh").read_text()
    func = script[script.index("# --- write_env"):script.index("# --- end write_env")]
    env = tmp_path / ".sf2-env"
    token = "export CLAUDE_CODE_OAUTH_TOKEN=sk-ant-oat01-abc_DEF-123"
    env.write_text('export PATH="/old"\nexport STALE=1\n' + token + "\n")
    run = f'SAFE_PATH=/safe/bin; {func}\nwrite_env "$1" "$2"'
    for _ in range(2):  # and again: re-running keeps it
        subprocess.run(["bash", "-c", run, "x", str(env), "/Users/sf2claude"], check=True)
        lines = env.read_text().splitlines()
        assert lines == ['export PATH="/safe/bin"', "export DISABLE_AUTOUPDATER=1",
                         'export TMPDIR="/Users/sf2claude/tmp"', token]
        assert env.stat().st_mode & 0o777 == 0o600
    env.unlink()
    subprocess.run(["bash", "-c", run, "x", str(env), "/Users/sf2chatgpt"], check=True)
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env.read_text() and not list(tmp_path.glob(".sf2-env.*"))


def test_setup_script_makes_the_core_folder_private_temp_and_skips_working_logins():
    script = (REPO / "ops" / "setup-player-users.sh").read_text()
    assert '"$ASSETS/system"' in script and 'chmod 700 "/Users/$U/tmp"' in script
    assert 'as sf2claude "claude auth status"' in script and 'as sf2chatgpt "$CODEX login status"' in script
    assert script.index("claude auth status") < script.index("read -rs TOKEN")
    assert ">> /Users/sf2claude/.sf2-env" not in script  # never appends a second token
    assert "practice --p1 dummy:random:1" in script
