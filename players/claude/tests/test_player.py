"""Offline tests for the player (no model calls: a fake CLI script stands in for `claude`).

uv run --project ../.. python -m pytest tests   (run from players/claude)
These are mocked runs, never counted as practice games.
"""
import json
import os
import re
import select
import signal
import stat
import struct
import subprocess
import sys
import textwrap
import time
import zlib
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import player as pl  # noqa: E402

MODEL = "claude-opus-5-5"


def make_png(path: Path, w: int = 8, h: int = 6) -> str:
    raw = b"".join(b"\x00" + bytes(v for x in range(w) for v in ((x * 30) % 256, (y * 40) % 256, 90))
                   for y in range(h))

    def chunk(t, body):
        return struct.pack(">I", len(body)) + t + body + struct.pack(">I", zlib.crc32(t + body) & 0xFFFFFFFF)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    path.write_bytes(data)
    return str(path)


# The fake CLI: logs its args, env names and prompt size, then runs the test's body. Helpers: emit(o), init(**kw)
# (a correct init message unless overridden), answer(text, usage=None) (assistant + success result).
PRELUDE = """
import json, sys, time, os
args = sys.argv[1:]
prompt = sys.stdin.read()
D = os.environ["TMPDIR"]  # the test's folder (TMPDIR is on the allowlist)
with open(D + "/fake_calls.jsonl", "a") as f:
    f.write(json.dumps({"args": args, "prompt_len": len(prompt), "env": sorted(os.environ),
                        "token": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")}) + "\\n")
def emit(o):
    sys.stdout.write(json.dumps(o) + "\\n"); sys.stdout.flush()
def init(**kw):
    o = {"type": "system", "subtype": "init", "model": "claude-opus-5-5", "tools": [], "mcp_servers": [],
         "apiKeySource": "none", "fast_mode_state": "off"}
    o.update(kw)
    emit({k: v for k, v in o.items() if v is not DROP})
DROP = object()
def answer(text, usage=None, model="claude-opus-5-5"):
    emit({"type": "assistant", "message": {"model": model, "content": [{"type": "text", "text": text}]}})
    emit({"type": "result", "subtype": "success", "is_error": False, "result": text,
          "modelUsage": usage if usage is not None else {"claude-opus-5-5": {}}})
"""


def fake_cli(tmp_path: Path, body: str) -> Path:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    exe = bindir / "claude"
    exe.write_text("#!" + sys.executable + "\n" + PRELUDE + textwrap.dedent(body))
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    return bindir


class Run:
    """The player started through ./run, with a fake CLI first on PATH (as the referee does: own process group)."""

    def __init__(self, tmp_path, body, extra_env=None, timeout_s=20):
        self.tmp = tmp_path
        bindir = fake_cli(tmp_path, body)
        env = dict(os.environ, PATH=f"{bindir}:{os.environ['PATH']}", CLAUDE_CODE_OAUTH_TOKEN="tok-x",
                   TMPDIR=str(tmp_path), **(extra_env or {}))
        self.calls = tmp_path / "fake_calls.jsonl"
        self.err = open(tmp_path / "stderr.log", "w")
        self.p = subprocess.Popen([str(HERE / "run")], cwd=HERE, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=self.err, env=env, start_new_session=True)
        self.send(hello(timeout_s))

    def send(self, line: str):
        self.p.stdin.write(line.encode())
        self.p.stdin.flush()

    def read_line(self, timeout: float):
        r, _, _ = select.select([self.p.stdout], [], [], timeout)
        return json.loads(self.p.stdout.readline()) if r else None

    def call_log(self):
        return [json.loads(x) for x in self.calls.read_text().splitlines()] if self.calls.exists() else []

    def stderr(self) -> str:
        return (self.tmp / "stderr.log").read_text()

    def bye(self):
        self.send('{"type": "bye"}\n')
        code = self.p.wait(10)
        rest = self.p.stdout.read()
        self.err.close()
        return code, rest


def hello(timeout_s=20):
    return json.dumps({"type": "hello", "player": "claude", "side": "P2", "character": "ken",
                       "buttons": ["up", "down", "left", "right", "LP", "MP", "HP", "LK", "MK", "HK"],
                       "frames_per_decision": 12, "answer_timeout_s": timeout_s, "say_max_chars": 200}) + "\n"


def decide(n, shot, attempt=1, keep=0):
    return json.dumps({"type": "decide", "decision": n, "attempt": attempt, "last_retained_decision": keep,
                       "game_id": "t", "set": 1, "game": 1, "round": 1, "side": "P2", "character": "ken",
                       "screenshot": shot,
                       "facts": {"timer": 99, "phase": "fighting",
                                 "p1": {"health": 176, "x": 205, "y": 192, "rounds_won": 0, "character": "ryu"},
                                 "p2": {"health": 176, "x": 307, "y": 192, "rounds_won": 0, "character": "ken"}}}) + "\n"


GOOD = """
init()
frames = [["down"], ["down", "left"], ["left", "HP"]] + [[] for _ in range(9)]
answer(json.dumps({"frames": frames, "say": "Fireball now."}))
"""

# A designated-model CLI that would happily answer: used to show the answer is rejected on an identity mismatch.
VALID_TEXT = 'json.dumps({"frames": [[] for _ in range(12)], "say": "Waiting."})'


@pytest.fixture
def shot(tmp_path):
    return make_png(tmp_path / "000001.png")


# ------------------------------------------------------------------------------------------------ the normal path
def test_reply_shape_args_and_allowlisted_env(tmp_path, shot):
    forbidden = {"ANTHROPIC_API_KEY": "k", "ANTHROPIC_AUTH_TOKEN": "t", "ANTHROPIC_BASE_URL": "http://x",
                 "ANTHROPIC_MODEL": "claude-haiku", "ANTHROPIC_DEFAULT_OPUS_MODEL": "m",
                 "ANTHROPIC_SMALL_FAST_MODEL": "m", "CLAUDE_CODE_USE_BEDROCK": "1", "CLAUDE_CODE_USE_VERTEX": "1",
                 "CLAUDE_CODE_USE_FOUNDRY": "1", "ANTHROPIC_BEDROCK_BASE_URL": "x", "ANTHROPIC_VERTEX_PROJECT_ID": "p",
                 "CLOUD_ML_REGION": "r", "AWS_PROFILE": "p", "CLAUDECODE": "1", "CLAUDE_EFFORT": "high",
                 "CLAUDE_CODE_EFFORT_LEVEL": "high", "MAX_THINKING_TOKENS": "9", "HTTPS_PROXY": "http://p",
                 "CLAUDE_CONFIG_DIR": "/tmp/x", "CLAUDE_CODE_SUBAGENT_MODEL": "m"}
    r = Run(tmp_path, GOOD, forbidden)
    r.send(decide(1, shot))
    reply = r.read_line(15)
    assert reply == {"decision": 1, "frames": [["down"], ["down", "left"], ["left", "HP"]] + [[]] * 9,
                     "say": "Fireball now."}
    code, rest = r.bye()
    assert code == 0 and rest == b""  # nothing else on stdout, ever
    [call] = r.call_log()
    assert call["prompt_len"] > 500  # the prompt (with the image) came on stdin
    args = call["args"]
    assert args[args.index("--tools") + 1] == ""
    assert args[args.index("--model") + 1] == MODEL
    assert args[args.index("--effort") + 1] == "low"
    assert not any("Decision 1" in a for a in args)  # no gameplay text on the command line
    assert set(call["env"]) <= set(pl.ENV_ALLOW) | set(pl.ENV_FIXED) | {"__CF_USER_TEXT_ENCODING", "PWD", "SHLVL", "_"}
    assert not set(call["env"]) & set(forbidden)
    assert call["token"] == "tok-x"  # the subscription login is passed on


def test_cli_env_is_an_allowlist():
    src = {"PATH": "/bin", "HOME": "/h", "CLAUDE_CODE_OAUTH_TOKEN": "t", "ANTHROPIC_API_KEY": "k",
           "ANTHROPIC_BASE_URL": "u", "ANTHROPIC_MODEL": "m", "CLAUDE_CODE_USE_BEDROCK": "1",
           "CLAUDE_CODE_USE_VERTEX": "1", "ANTHROPIC_VERTEX_PROJECT_ID": "p", "CLAUDE_EFFORT": "high"}
    assert pl.cli_env(src) == {"PATH": "/bin", "HOME": "/h", "CLAUDE_CODE_OAUTH_TOKEN": "t",
                               "DISABLE_AUTOUPDATER": "1"}


# ------------------------------------------------------------------------- (1) no retry: first answer unchanged
def test_eleven_frame_answer_sent_unchanged_with_one_call(tmp_path, shot):
    body = """
init()
answer(json.dumps({"frames": [["HP"]] * 11, "say": "Too short."}))
"""
    r = Run(tmp_path, body)
    r.send(decide(5, shot))
    assert r.read_line(15) == {"decision": 5, "frames": [["HP"]] * 11, "say": "Too short."}  # not padded or fixed
    assert r.read_line(3) is None  # and nothing after it
    assert len(r.call_log()) == 1  # never asked again
    r.bye()
    assert "CALLS=1 UNUSABLE sent unchanged" in r.stderr()


def test_non_json_answer_sent_as_text_with_one_call(tmp_path, shot):
    body = """
init()
answer("I would throw a fireball here")
"""
    r = Run(tmp_path, body)
    r.send(decide(6, shot))
    assert r.read_line(15) == {"decision": 6, "model_text": "I would throw a fireball here"}
    assert len(r.call_log()) == 1
    r.bye()


def test_unusable_object_never_forwards_an_error_key(tmp_path, shot):
    body = """
init()
answer(json.dumps({"error": "usage_limit", "frames": [["left", "right"]] * 12, "say": "Mash."}))
"""
    r = Run(tmp_path, body)
    r.send(decide(7, shot))
    assert r.read_line(15) == {"decision": 7, "frames": [["left", "right"]] * 12, "say": "Mash."}
    assert len(r.call_log()) == 1
    r.bye()


def test_no_retry_note_in_code():
    src = (HERE / "player.py").read_text()
    assert "RETRY" not in src and "MAX_TRIES" not in src


# ---------------------------------------------------------------- (4) identity checks reject, they do not warn
@pytest.mark.parametrize("init_kw, why", [
    ('model="claude-sonnet-5-5"', "init model"),
    ('tools=["Bash", "Read"]', "init tools"),
    ('tools=DROP', "init tools"),
    ('tools=None', "init tools"),
    ('apiKeySource="ANTHROPIC_API_KEY"', "apiKeySource"),
    ('mcp_servers=[{"name": "x"}]', "mcp_servers"),
    ('fast_mode_state="on"', "fast_mode_state"),
])
def test_init_mismatch_rejects_answer(tmp_path, shot, init_kw, why):
    body = f"""
init({init_kw})
answer({VALID_TEXT})
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(8, shot))
    assert r.read_line(4.5) is None  # nothing sent: the referee counts the decision as late
    assert len(r.call_log()) == 1
    r.bye()
    assert "CLI identity check failed" in r.stderr() and why in r.stderr()


@pytest.mark.parametrize("body, why", [
    (f"answer({VALID_TEXT})", "before the CLI's init message"),  # no init at all
    (f"init()\nanswer({VALID_TEXT}, usage={{'claude-opus-5-5': {{}}, 'claude-haiku-5-5': {{}}}})", "modelUsage"),
    (f"init()\nanswer({VALID_TEXT}, usage={{'claude-sonnet-5-5': {{}}}})", "modelUsage"),
    (f"init()\nanswer({VALID_TEXT}, usage={{}})", "modelUsage"),
    (f"init()\nanswer({VALID_TEXT}, model='claude-sonnet-5-5')", "assistant message from model"),
])
def test_result_identity_mismatch_rejects_answer(tmp_path, shot, body, why):
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(9, shot))
    assert r.read_line(4.5) is None
    r.bye()
    assert "CLI identity check failed" in r.stderr() and why in r.stderr()


def test_real_cli_init_shape_passes():
    # Field values seen from the real CLI (claude 2.1.337) with the player's arguments and environment.
    real = {"type": "system", "subtype": "init", "model": MODEL, "tools": [], "mcp_servers": [],
            "apiKeySource": "none", "fast_mode_state": "off", "permissionMode": "default"}
    assert pl.init_mismatch(real) is None
    assert pl.result_mismatch({"modelUsage": {MODEL: {"inputTokens": 1}}}) is None


# ------------------------------------------------------------------------------------- (5) down classification
@pytest.mark.parametrize("body, expect", [
    ('init()\nemit({"type": "assistant", "error": "authentication_failed", "message": {"model": "<synthetic>", '
     '"content": [{"type": "text", "text": "x"}]}})\nemit({"type": "result", "subtype": "success", "is_error": True, '
     '"result": "x"})\nsys.exit(1)', "auth"),
    ('init()\nemit({"type": "result", "subtype": "success", "is_error": True, "result": "x", "api_error_status": 429})'
     '\nsys.exit(1)', "usage_limit"),
    ('init()\nemit({"type": "result", "subtype": "success", "is_error": True, '
     '"result": "Not logged in · Please run /login"})\nsys.exit(1)', "auth"),
])
def test_structured_or_exact_errors_send_down_signal(tmp_path, shot, body, expect):
    r = Run(tmp_path, body)
    r.send(decide(3, shot))
    assert r.read_line(15) == {"decision": 3, "error": expect}
    r.bye()


def test_incidental_error_text_does_not_signal_down(tmp_path, shot):
    body = """
init()
emit({"type": "result", "subtype": "success", "is_error": True,
      "result": "Request 14290 failed: oauth credential cache will reset at noon (code 4290)"})
sys.exit(1)
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(3, shot))
    assert r.read_line(4.5) is None  # an honest failure, never a fake down signal
    r.bye()


@pytest.mark.parametrize("text", [
    "Request id 14290 failed", "error 4290", "API Error: 4291 something", "API Error: 1429 x",
    "oauth refresh in progress", "OAuth token cache warm", "credential helper printed a note",
    "Your usage resets at 5pm", "limit will reset soon", "Something about /login pages", "401",
    "status 401 in a log line", "Overloaded", "API Error: 529 overloaded",
])
def test_classifier_ignores_incidental_text(text):
    assert pl.classify_error(text, "", [], [], 1)["kind"] == "error"
    assert pl.classify_error("", text, [], [], 1)["kind"] == "error"


@pytest.mark.parametrize("text, kind", [
    ("Not logged in · Please run /login", "auth"),
    ("Invalid API key · Please run /login", "auth"),
    ("API Error: 401 {\"type\":\"error\"}", "auth"),
    ("Claude AI usage limit reached|1796720400", "usage_limit"),
    ("You've hit your limit · resets 5pm (America/New_York)", "usage_limit"),
    ("You've hit your weekly limit", "usage_limit"),
    ("API Error: 429 {\"type\":\"error\"}", "usage_limit"),
])
def test_classifier_exact_diagnostics(text, kind):
    assert pl.classify_error(text, "", [], [], 1)["kind"] == kind


def test_classifier_structured_fields():
    assert pl.classify_error("", "", [], [401], 1)["kind"] == "auth"
    assert pl.classify_error("", "", [], [429], 1)["kind"] == "usage_limit"
    assert pl.classify_error("", "", [], [14290], 1)["kind"] == "error"
    assert pl.classify_error("", "", ["rate_limit"], [], 1)["kind"] == "usage_limit"
    assert pl.classify_error("", "", ["authentication_failed"], [], 1)["kind"] == "auth"
    assert pl.classify_error("", "", ["overloaded"], [529], 1)["kind"] == "error"
    assert pl.classify_error("", "", ["server_error"], [500], 1)["kind"] == "error"


def test_plain_cli_failure_fails_decision_without_retry(tmp_path, shot):
    body = """
sys.stderr.write("TypeError: boom\\n")
sys.exit(3)
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(4, shot))
    assert r.read_line(4.5) is None
    assert len(r.call_log()) == 1
    r.bye()


# ------------------------------------------------------------------------------- (3) the screenshot is required
def test_missing_screenshot_fails_decision_without_model_call(tmp_path):
    r = Run(tmp_path, GOOD, timeout_s=3)
    r.send(decide(2, str(tmp_path / "nope.png")))
    assert r.read_line(4.5) is None  # no reply and no fake down signal
    assert r.call_log() == []  # the model was not asked without the image
    r.bye()
    assert "no current screenshot" in r.stderr()


def test_non_png_screenshot_fails_decision(tmp_path):
    bad = tmp_path / "000002.png"
    bad.write_bytes(b"")
    r = Run(tmp_path, GOOD, timeout_s=3)
    r.send(decide(2, str(bad)))
    assert r.read_line(4.5) is None
    assert r.call_log() == []
    r.bye()


def test_build_content_requires_current_screenshot(tmp_path):
    msg = json.loads(decide(1, str(tmp_path / "missing.png")))
    with pytest.raises(pl.NoScreenshot):
        pl.build_content(msg, None, [])
    msg["screenshot"] = make_png(tmp_path / "ok.png")
    blocks = pl.build_content(msg, None, [])
    assert [b["type"] for b in blocks] == ["text", "text", "image", "text"]


# ------------------------------------------------------------------------------ (2) fixed template, numbers only
def _facts_msg(x1, x2, side="P1"):
    m = json.loads(decide(1, "/x.png"))
    m["side"] = side
    m["facts"]["p1"]["x"], m["facts"]["p2"]["x"] = x1, x2
    return m


def test_facts_text_is_one_fixed_template():
    texts = [pl.facts_text(_facts_msg(a, b, s), None)
             for a, b in ((205, 307), (307, 205), (250, 250), (None, 250)) for s in ("P1", "P2")]
    shapes = {re.sub(r"[+-]?\d+|\?|None|P[12]|ryu|ken", "#", t, flags=re.I) for t in texts}
    assert len(shapes) == 1, shapes
    for t in texts:
        assert not re.search(r"to your (right|left)|at your x|is (right|left)|facing|close|far|range", t, re.I)
    assert "dx = opponent x - your x = +102; |dx| = 102." in pl.facts_text(_facts_msg(205, 307), None)
    assert "dx = opponent x - your x = -102; |dx| = 102." in pl.facts_text(_facts_msg(307, 205), None)
    assert "dx = opponent x - your x = +0; |dx| = 0." in pl.facts_text(_facts_msg(250, 250), None)


# ------------------------------------------------------------------------- (6) resume history filtering
def _rec(attempt, n):
    return {"decision": n, "round": 1, "facts": {}, "frames": [[]] * 12, "say": "x.", "sent": True, "valid": True,
            "attempt": attempt}


def test_history_filtered_only_on_attempt_transition():
    p = pl.Player()
    p._enter_attempt({"attempt": 1, "last_retained_decision": 0})
    p.history.extend(_rec(1, n) for n in (5, 6, 7, 8, 9))
    p.prev = {"decision": 9, "screenshot": "/x/000009.png", "facts": {}}
    p._enter_attempt({"attempt": 2, "last_retained_decision": 7})  # transition: void 8 and 9 of attempt 1
    assert [h["decision"] for h in p.history] == [5, 6, 7] and p.prev is None
    p.history.extend(_rec(2, n) for n in (8, 9, 10))  # attempt 2 asks 8, 9, 10 again
    p.prev = {"decision": 10, "screenshot": "/x/000010.png", "facts": {}}
    for n in (11, 12):  # later decisions of the same attempt keep everything of this attempt
        p._enter_attempt({"attempt": 2, "last_retained_decision": 7, "decision": n})
    assert [h["decision"] for h in p.history] == [5, 6, 7, 8, 9, 10] and p.prev["decision"] == 10
    p._enter_attempt({"attempt": 3, "last_retained_decision": 9})
    assert [h["decision"] for h in p.history] == [5, 6, 7, 8, 9] and p.prev is None


def test_resumed_attempt_keeps_its_own_history_in_prompt(tmp_path, shot):
    """End to end: in attempt 2 (last retained 50), decision 52's prompt still shows decision 51's turn."""
    body = """
init()
open(D + "/prompts.txt", "a").write(json.dumps(prompt) + "\\n")
answer(json.dumps({"frames": [[] for _ in range(12)], "say": "Waiting."}))
"""
    r = Run(tmp_path, body)
    shot2 = make_png(tmp_path / "000052.png")
    r.send(decide(51, shot, attempt=2, keep=50))
    assert r.read_line(15)["decision"] == 51
    r.send(decide(52, shot2, attempt=2, keep=50))
    assert r.read_line(15)["decision"] == 52
    r.bye()
    prompts = [json.loads(x) for x in (tmp_path / "prompts.txt").read_text().splitlines()]
    assert "decision 51 round 1" in prompts[1] and "Previous screenshot (decision 51)" in prompts[1]


# ---------------------------------------------------------------------------------- (7) stopping kills the CLI
SLEEPER = """
open(D + "/pid", "w").write(str(os.getpid()))
time.sleep(60)
"""


def _wait_pid(tmp_path):
    pidfile = tmp_path / "pid"
    for _ in range(200):
        if pidfile.exists() and pidfile.read_text():
            return int(pidfile.read_text())
        time.sleep(0.05)
    raise AssertionError("fake CLI did not start")


def _gone(pid, within=3.0):
    t = time.monotonic()
    while time.monotonic() - t < within:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def test_bye_cancels_outstanding_call(tmp_path, shot):
    r = Run(tmp_path, SLEEPER)
    r.send(decide(6, shot))
    pid = _wait_pid(tmp_path)
    t = time.monotonic()
    code, rest = r.bye()
    assert code == 0 and time.monotonic() - t < 3 and rest == b""
    assert _gone(pid)


def test_sigterm_to_player_group_kills_cli_group(tmp_path, shot):
    r = Run(tmp_path, SLEEPER)
    r.send(decide(6, shot))
    pid = _wait_pid(tmp_path)
    assert os.getpgid(pid) != r.p.pid  # the CLI is in its own group, out of reach of the referee's group signal
    os.killpg(r.p.pid, signal.SIGTERM)  # what the referee does after the bye grace
    r.p.wait(5)
    assert _gone(pid), "the model CLI survived the player's SIGTERM"
    r.err.close()
    assert "signal 15: stopping" in r.stderr()
    assert "shutdown: cancelled 1 model call(s)" in r.stderr()


# --------------------------------------------------------------------------------------------------- the rest
def test_problem_with_matches_rules():
    ok = {"frames": [[] for _ in range(12)], "say": "Waiting."}
    assert pl.problem_with(ok) is None
    assert pl.problem_with({**ok, "say": "One. Two."})
    assert pl.problem_with({**ok, "say": "Wait (then hit)."}) is None
    assert pl.problem_with({**ok, "frames": [["left", "right"]] + [[]] * 11})
    assert pl.problem_with({**ok, "frames": [["jump"]] + [[]] * 11})
    assert pl.problem_with({**ok, "frames": [[]] * 11})
    assert pl.problem_with({**ok, "say": "x" * 201})
    assert pl.parse_answer('```json\n{"a": 1}\n```') == ({"a": 1}, None)
    assert pl.summarize_frames([["down"], ["down"], []]) == "down x2, none x1"


def test_prompt_colours_follow_character():
    text = (HERE / "prompt.md").read_text()
    assert "depend on the seat" not in text
    assert "Colours follow the character, not the seat" in text


# ================================================================== follow-up review: strict JSON, one answer only
F12 = [[] for _ in range(12)]
USABLE = json.dumps({"frames": F12, "say": "Wait."})
ELEVEN = json.dumps({"frames": F12[:11], "say": "Short."})


def _fence(s, info="json"):
    return f"```{info}\n{s}\n```"


@pytest.mark.parametrize("text", [
    USABLE,
    "\n  " + USABLE + " \r\n",
    _fence(USABLE),
    _fence(USABLE, info=""),
    "```" + USABLE + "```",
])
def test_one_unambiguous_answer_is_usable(text):
    reply, why = pl.reply_for(4, text)
    assert why is None and reply == {"decision": 4, "frames": F12, "say": "Wait."}


@pytest.mark.parametrize("text, why", [
    (_fence(ELEVEN) + "\n" + _fence(USABLE), "code fence"),  # earlier 11-frame plan, later 12-frame plan
    (_fence("{\"frames\": [[]], \"say\": ") + "\n" + _fence(USABLE), "code fence"),  # earlier malformed, later usable
    ("{\"frames\": oops}\n" + _fence(USABLE), "outside a code fence"),
    (ELEVEN + "\n" + USABLE, "Extra data"),  # two bare objects
    (USABLE + USABLE, "Extra data"),
    ("Here is my move: " + USABLE, "not one strict JSON value"),  # prose around the JSON
    (USABLE + "\nThat should work.", "Extra data"),
    ('{"frames": %s, "say": "Wait.", "x": NaN}' % json.dumps(F12), "NaN"),  # bare NaN in an extra field
    ('{"frames": %s, "say": "Wait.", "x": [Infinity]}' % json.dumps(F12), "Infinity"),
    ('{"frames": %s, "say": "Wait.", "x": {"y": -Infinity}}' % json.dumps(F12), "Infinity"),
    ('{"frames": %s, "say": "Wait.", "x": 1e999}' % json.dumps(F12), "non-finite"),
    ('{"frames": %s, "frames": %s, "say": "Wait."}' % (json.dumps(F12[:11]), json.dumps(F12)), "duplicate"),
    ('{"frames": %s, "say": "Wait.", "m": {"a": 1, "a": 2}}' % json.dumps(F12), "duplicate"),
    ("[" * 100000 + "]" * 100000, "nested too deeply"),
    ("", "not one strict JSON value"),
])
def test_ambiguous_or_invalid_answer_is_sent_raw(text, why):
    reply, reason = pl.reply_for(4, text)
    assert reply == {"decision": 4, "model_text": text}  # the raw text, nothing selected or repaired
    assert reason is not None and why in reason


def test_single_unusable_object_keeps_its_own_values():
    reply, reason = pl.reply_for(4, _fence(ELEVEN))
    assert reply == {"decision": 4, "frames": F12[:11], "say": "Short."} and "12" in reason


def test_competing_texts_flag_always_sends_raw():
    reply, reason = pl.reply_for(4, USABLE, competing=True)
    assert reply == {"decision": 4, "model_text": USABLE} and "several" in reason


def test_two_fenced_plans_end_to_end_earlier_never_replaced(tmp_path, shot):
    text = _fence(ELEVEN) + "\n\nOr better:\n" + _fence(USABLE)
    r = Run(tmp_path, f"init()\nanswer({json.dumps(text)})\n")
    r.send(decide(5, shot))
    assert r.read_line(15) == {"decision": 5, "model_text": text}
    assert r.read_line(2) is None and len(r.call_log()) == 1
    r.bye()
    assert "CALLS=1 UNUSABLE sent unchanged" in r.stderr()


def test_nan_in_extra_field_end_to_end_is_broken_raw(tmp_path, shot):
    text = '{"frames": %s, "say": "Wait.", "confidence": NaN}' % json.dumps(F12)
    r = Run(tmp_path, f"init()\nanswer({json.dumps(text)})\n")
    r.send(decide(5, shot))
    assert r.read_line(15) == {"decision": 5, "model_text": text}
    r.bye()


def _two_texts_body(first, second, result_text):
    return f"""
init()
emit({{"type": "assistant", "message": {{"model": "claude-opus-5-5", "content": [{{"type": "text", "text": {json.dumps(first)}}}]}}}})
emit({{"type": "assistant", "message": {{"model": "claude-opus-5-5", "content": [{{"type": "text", "text": {json.dumps(second)}}}]}}}})
emit({{"type": "result", "subtype": "success", "is_error": False, "result": {json.dumps(result_text)},
      "modelUsage": {{"claude-opus-5-5": {{}}}}}})
"""


def test_several_assistant_texts_are_not_joined_or_replaced(tmp_path, shot):
    # The CLI's result names only the later, usable plan; the earlier 11-frame one must not be dropped for it.
    r = Run(tmp_path, _two_texts_body(ELEVEN, USABLE, USABLE))
    r.send(decide(6, shot))
    assert r.read_line(15) == {"decision": 6, "model_text": ELEVEN + "\n\n" + USABLE}
    assert len(r.call_log()) == 1
    r.bye()
    assert "several answer texts" in r.stderr()


def test_result_text_differing_from_the_one_assistant_text_is_competing(tmp_path, shot):
    body = f"""
init()
emit({{"type": "assistant", "message": {{"model": "claude-opus-5-5", "content": [{{"type": "text", "text": {json.dumps(ELEVEN)}}}]}}}})
emit({{"type": "result", "subtype": "success", "is_error": False, "result": {json.dumps(USABLE)},
      "modelUsage": {{"claude-opus-5-5": {{}}}}}})
"""
    r = Run(tmp_path, body)
    r.send(decide(6, shot))
    assert r.read_line(15) == {"decision": 6, "model_text": ELEVEN + "\n\n" + USABLE}
    r.bye()


def test_thinking_block_plus_one_text_is_one_answer(tmp_path, shot):
    body = f"""
init()
emit({{"type": "assistant", "message": {{"model": "claude-opus-5-5", "content": [{{"type": "thinking", "thinking": "hmm"}}]}}}})
answer({json.dumps(USABLE)})
"""
    r = Run(tmp_path, body)
    r.send(decide(6, shot))
    assert r.read_line(15) == {"decision": 6, "frames": F12, "say": "Wait."}
    r.bye()


# ================================================= follow-up review: classifier precedence and pre-init failures
@pytest.mark.parametrize("text, codes, statuses", [
    ("You've hit your output token limit · try a shorter prompt", ["invalid_request"], []),
    ("You've reached your usage limit", ["invalid_request"], []),  # structured unrelated wins over text
    ("API Error: 429 {\"type\":\"error\"}", ["invalid_request_error"], []),
    ("You've hit your limit · resets 5pm", ["overloaded_error"], [529]),
    ("Not logged in · Please run /login", ["server_error"], [500]),
    ("Claude AI usage limit reached|1796720400", [], [400]),
    ("API Error: Claude's response exceeded the 32000 output token maximum", ["max_output_tokens"], []),
])
def test_known_unrelated_structured_error_beats_text(text, codes, statuses):
    assert pl.classify_error(text, "", codes, statuses, 1)["kind"] == "error"
    assert pl.classify_error("", text, codes, statuses, 1)["kind"] == "error"


@pytest.mark.parametrize("text", [
    "You've hit your output token limit", "You've reached your max_tokens limit",
    "You've hit your context limit · start a new conversation", "You've reached your token limit",
])
def test_token_limit_text_is_never_a_usage_limit(text):
    assert pl.classify_error(text, "", [], [], 1)["kind"] == "error"


def test_structured_down_still_wins_and_text_fallback_still_works():
    assert pl.classify_error("", "", ["rate_limit", "invalid_request"], [], 1)["kind"] == "usage_limit"
    assert pl.classify_error("", "", ["invalid_request"], [429], 1)["kind"] == "usage_limit"
    assert pl.classify_error("You've hit your limit · resets 5pm", "", ["unknown"], [], 1)["kind"] == "usage_limit"
    assert pl.classify_error("You've hit your limit · resets 5pm", "", [], [], 1)["kind"] == "usage_limit"


def test_invalid_request_output_limit_end_to_end_is_not_down(tmp_path, shot):
    body = """
init()
emit({"type": "assistant", "error": "invalid_request", "is_api_error_message": True,
      "message": {"model": "<synthetic>", "content": [{"type": "text", "text": "You've hit your output token limit"}]}})
emit({"type": "result", "subtype": "success", "is_error": True, "result": "You've hit your output token limit",
      "api_error_type": "invalid_request_error"})
sys.exit(1)
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(3, shot))
    assert r.read_line(4.5) is None  # an honest failure, not a down signal
    r.bye()
    assert "CALLS=1 error" in r.stderr()


@pytest.mark.parametrize("body, expect", [
    # no init at all: an explicit structured failure still reaches the classifier
    ('emit({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "x", '
     '"api_error_status": 429})\nsys.exit(1)', "usage_limit"),
    ('emit({"type": "assistant", "error": "authentication_failed", "is_api_error_message": True, '
     '"message": {"model": "<synthetic>", "content": [{"type": "text", "text": "Not logged in · Please run /login"}]}})'
     '\nemit({"type": "result", "subtype": "success", "is_error": True, "result": "Not logged in · Please run /login"})'
     '\nsys.exit(1)', "auth"),
    ('emit({"type": "assistant", "error": "rate_limit", "message": {"model": "<synthetic>", "content": []}})'
     '\nsys.exit(1)', "usage_limit"),
    # init came after the error
    ('emit({"type": "result", "is_error": True, "result": "x", "api_error_status": 401})\ninit()\nsys.exit(1)',
     "auth"),
])
def test_structured_failure_before_init_is_classified(tmp_path, shot, body, expect):
    r = Run(tmp_path, body)
    r.send(decide(3, shot))
    assert r.read_line(15) == {"decision": 3, "error": expect}
    assert len(r.call_log()) == 1
    r.bye()


def test_success_before_init_is_still_an_identity_failure(tmp_path, shot):
    body = """
emit({"type": "result", "subtype": "success", "is_error": False, "result": "x", "modelUsage": {"claude-opus-5-5": {}}})
init()
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(3, shot))
    assert r.read_line(4.5) is None
    r.bye()
    assert "result message before the CLI's init message" in r.stderr()


def test_api_error_message_then_success_result_is_never_played(tmp_path, shot):
    body = f"""
init()
emit({{"type": "assistant", "error": "server_error", "is_api_error_message": True,
      "message": {{"model": "<synthetic>", "content": [{{"type": "text", "text": {json.dumps(USABLE)}}}]}}}})
emit({{"type": "result", "subtype": "success", "is_error": False, "result": {json.dumps(USABLE)},
      "modelUsage": {{"claude-opus-5-5": {{}}}}}})
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(3, shot))
    assert r.read_line(4.5) is None  # an API-error text is never an answer
    r.bye()


# ======================================================== follow-up review: stop signal during the CLI's launch
@pytest.fixture
def in_process(tmp_path, monkeypatch):
    """The player's main loop run in this (main) thread, with a fake CLI on PATH, its protocol output in a pipe and
    the stop-signal handlers installed (restored afterwards)."""
    bindir = fake_cli(tmp_path, SLEEPER)
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    out_r, out_w = os.pipe()
    monkeypatch.setattr(pl, "_PROTO", os.fdopen(out_w, "w", encoding="utf-8", buffering=1))
    monkeypatch.setattr(pl, "_CLOSING", False)
    pl._LIVE.clear()
    in_r, in_w = os.pipe()
    waker = pl.Waker()
    old = waker.install()
    try:
        yield {"in_r": in_r, "in_w": in_w, "out_r": out_r, "waker": waker}
    finally:
        for s, h in old.items():
            signal.signal(s, h)
        waker.close()
        for fd in (in_r, in_w, out_r):
            os.close(fd)
        pl._LIVE.clear()


def _signal_when(event, record):
    def go():
        assert event.wait(10), "the trigger point was never reached"
        record.append(time.monotonic())
        os.kill(os.getpid(), signal.SIGTERM)
    th = __import__("threading").Thread(target=go, daemon=True)
    th.start()
    return th


def _no_output(fd):
    r, _, _ = select.select([fd], [], [], 0)
    return not r


def test_sigterm_during_popen_waits_for_handle_and_kills_launch_group(tmp_path, monkeypatch, in_process, shot):
    import threading
    real_popen = subprocess.Popen
    entered, procs, published = threading.Event(), [], []

    class SlowPopen(real_popen):  # the signal lands while the launch is in progress
        def __init__(self, *a, **kw):
            entered.set()
            time.sleep(0.8)
            super().__init__(*a, **kw)
            published.append(time.monotonic())
            procs.append(self)
    monkeypatch.setattr(pl.subprocess, "Popen", SlowPopen)
    os.write(in_process["in_w"], (hello() + decide(9, shot)).encode())
    signalled = []
    _signal_when(entered, signalled)
    code = pl.serve(pl.Player(), in_process["in_r"], in_process["waker"])  # main thread, as in the real player
    returned = time.monotonic()
    assert code == 128 + signal.SIGTERM
    assert len(procs) == 1, "the launch in progress must complete and be published, not be abandoned"
    assert signalled[0] < published[0] <= returned  # signal during Popen; shutdown waited for the handle
    p = procs[0]
    assert p.wait(5) == -signal.SIGKILL  # the launched CLI was killed by the synchronized shutdown
    with pytest.raises(ProcessLookupError):
        os.killpg(p.pid, 0)  # nothing of its process group is left
    assert pl._CLOSING
    assert _no_output(in_process["out_r"])  # no reply after the stop


def test_sigterm_before_launch_means_no_cli_ever_starts(tmp_path, monkeypatch, in_process, shot):
    import threading
    real_build, real_popen = pl.build_content, subprocess.Popen
    building, launches = threading.Event(), []

    def slow_build(*a, **kw):  # the signal lands after decide, before the call is registered
        building.set()
        time.sleep(0.6)
        return real_build(*a, **kw)

    class CountingPopen(real_popen):
        def __init__(self, *a, **kw):
            launches.append(a)
            super().__init__(*a, **kw)
    monkeypatch.setattr(pl, "build_content", slow_build)
    monkeypatch.setattr(pl.subprocess, "Popen", CountingPopen)
    os.write(in_process["in_w"], (hello() + decide(9, shot)).encode())
    _signal_when(building, [])
    assert pl.serve(pl.Player(), in_process["in_r"], in_process["waker"]) == 128 + signal.SIGTERM
    time.sleep(1.5)  # long after the job thread went on
    assert launches == [] and not (tmp_path / "pid").exists()
    assert _no_output(in_process["out_r"])


def test_signal_handler_only_wakes_the_loop():
    waker = pl.Waker()
    try:
        waker.handler(signal.SIGTERM, None)  # must not exit, kill or take a lock
        waker.handler(signal.SIGHUP, None)
        assert waker.signum == signal.SIGTERM  # the first stop signal decides the exit code
        r, _, _ = select.select([waker.r], [], [], 0)
        assert r == [waker.r]
    finally:
        waker.close()


def test_handler_source_does_not_exit_or_kill():
    import inspect
    src = inspect.getsource(pl.Waker.handler)
    assert "_exit" not in src and "kill" not in src and "lock" not in src.lower()


def test_sigterm_while_idle_exits_promptly(tmp_path):
    r = Run(tmp_path, GOOD)
    time.sleep(1.5)  # let the player reach its main loop
    os.killpg(r.p.pid, signal.SIGTERM)
    r.p.wait(5)
    r.err.close()
    assert "signal 15: stopping" in r.stderr()


# ============================================ third review: (3) strict bare JSON first, one optional outer fence
TICKS = "```"
SAY_TICKS = json.dumps({"frames": F12, "say": f"Quote {TICKS} then {TICKS}json fence words."})
SAY_TICKS_VALUE = f"Quote {TICKS} then {TICKS}json fence words."


@pytest.mark.parametrize("text", [
    SAY_TICKS,  # bare JSON whose say holds literal triple backticks
    "\r\n " + SAY_TICKS + "\n",
    _fence(SAY_TICKS),  # one optional outer fence around it (backticks inside the string are untouched)
    _fence(SAY_TICKS, info=""),
    TICKS + SAY_TICKS + TICKS,
])
def test_embedded_backticks_and_optional_outer_fence_are_usable(text):
    reply, why = pl.reply_for(3, text)
    assert why is None and reply == {"decision": 3, "frames": F12, "say": SAY_TICKS_VALUE}


@pytest.mark.parametrize("text", [
    USABLE + "\n" + _fence(USABLE),  # bare plan, then a fenced plan
    _fence(USABLE) + "\n" + USABLE,  # fenced plan, then a bare one
    _fence(SAY_TICKS) + "\n" + _fence(USABLE),  # competing fenced plans, backticks inside the first
    _fence(_fence(USABLE)),  # a fence inside the outer fence is not unwrapped
    "Plan:\n" + _fence(USABLE),  # prose before the fence
    _fence(USABLE) + "\nDone.",  # prose after the fence
    TICKS + "json\n" + USABLE,  # unclosed fence
    SAY_TICKS + SAY_TICKS,
])
def test_competing_or_partial_fences_stay_broken(text):
    reply, reason = pl.reply_for(3, text)
    assert reply == {"decision": 3, "model_text": text} and reason is not None


BAD_VALUES = ["NaN", "-NaN", "Infinity", "-Infinity", "1e999", "1E999", "-1e400", "1e+999", "2.5E+308",
              "[1, {\"q\": 1e999}]"]


@pytest.mark.parametrize("value", BAD_VALUES)
@pytest.mark.parametrize("wrap", [lambda s: s, _fence, lambda s: TICKS + s + TICKS])
def test_nonfinite_anywhere_is_broken_bare_or_fenced(value, wrap):
    text = wrap('{"frames": %s, "say": "Wait.", "extra": {"deep": [%s]}}' % (json.dumps(F12), value))
    reply, reason = pl.reply_for(3, text)
    assert reply == {"decision": 3, "model_text": text} and reason is not None


@pytest.mark.parametrize("obj", [
    '{"frames": %s, "say": "A.", "say": "B."}' % json.dumps(F12),
    '{"frames": %s, "frames": %s, "say": "Wait."}' % (json.dumps(F12), json.dumps(F12)),  # even equal values
    '{"frames": %s, "say": "Wait.", "x": [{"k": 1, "k": 1}]}' % json.dumps(F12),
    '{"frames": %s, "say": "Use %s.", "say": "Wait."}' % (json.dumps(F12), TICKS),
])
@pytest.mark.parametrize("wrap", [lambda s: s, _fence])
def test_duplicate_keys_anywhere_are_broken_bare_or_fenced(obj, wrap):
    text = wrap(obj)
    reply, reason = pl.reply_for(3, text)
    assert reply == {"decision": 3, "model_text": text} and "duplicate" in reason


def test_finite_exponents_and_huge_integers_are_strict_json():
    text = '{"frames": %s, "say": "Wait.", "a": 1e308, "b": -2.5E-400, "c": %s}' % (json.dumps(F12), "9" * 5000)
    assert pl.reply_for(3, text) == ({"decision": 3, "frames": F12, "say": "Wait."}, None)
    huge = '{"frames": [[%s]] , "say": "Wait."}' % ("7" * 5000)  # valid JSON, unusable frames: kept as given
    reply, reason = pl.reply_for(3, huge)
    assert reply == {"decision": 3, "frames": [[int("7" * 5000)]], "say": "Wait."} and reason
    assert json.loads(json.dumps(reply)) == reply  # and the reply line can be written


def test_embedded_backticks_end_to_end_usable(tmp_path, shot):
    r = Run(tmp_path, f"init()\nanswer({json.dumps(SAY_TICKS)})\n")
    r.send(decide(4, shot))
    assert r.read_line(15) == {"decision": 4, "frames": F12, "say": SAY_TICKS_VALUE}
    r.bye()


# ===================================== third review: (1) every explicit text block counts, even an empty first one
def _emits(*objs):
    return "\n".join(f"emit(json.loads({json.dumps(json.dumps(o))}))" for o in objs)


def _asst(content):
    return {"type": "assistant", "message": {"model": MODEL, "content": content}}


def _result(text=None):
    o = {"type": "result", "subtype": "success", "is_error": False, "modelUsage": {MODEL: {}}}
    if text is not None:
        o["result"] = text
    return o


def _stream(*objs):
    return "init()\n" + _emits(*objs) + "\n"


TXT = lambda s: {"type": "text", "text": s}  # noqa: E731
THINK = {"type": "thinking", "thinking": "plan a fireball", "signature": "x"}


@pytest.mark.parametrize("objs, raw", [
    # empty first text block (own message), then a valid plan: never replaced by the later plan
    ((_asst([TXT("")]), _asst([TXT(USABLE)]), _result(USABLE)), "\n\n" + USABLE),
    ((_asst([TXT(""), TXT(USABLE)]), _result(USABLE)), "\n\n" + USABLE),  # same message
    ((_asst([THINK, TXT(""), TXT(USABLE)]), _result(USABLE)), "\n\n" + USABLE),
    ((_asst([TXT("")]), _result(USABLE)), "\n\n" + USABLE),  # only an empty block; the result names a plan
    ((_asst([{"type": "text"}]), _asst([TXT(USABLE)]), _result(USABLE)), "\n\n" + USABLE),  # text missing
    ((_asst([{"type": "text", "text": None}]), _result(USABLE)), "\n\n" + USABLE),  # text not a string
    ((_asst(""), _asst([TXT(USABLE)]), _result(USABLE)), "\n\n" + USABLE),  # string content counts as a block
    ((_asst([TXT("   ")]), _asst([TXT(USABLE)]), _result(USABLE)), "   \n\n" + USABLE),  # blank first
    ((_asst([TXT("{bad")]), _asst([TXT(USABLE)]), _result(USABLE)), "{bad\n\n" + USABLE),  # invalid first
    ((_asst([TXT("")]), _result("")), ""),  # one empty answer: broken as it is
    ((_asst([TXT("")]), _result()), ""),
])
def test_empty_or_invalid_first_text_is_never_replaced(tmp_path, shot, objs, raw):
    r = Run(tmp_path, _stream(*objs))
    r.send(decide(7, shot))
    assert r.read_line(15) == {"decision": 7, "model_text": raw}
    assert r.read_line(1) is None and len(r.call_log()) == 1
    r.bye()


@pytest.mark.parametrize("objs", [
    (_asst([THINK]), _asst([TXT(USABLE)]), _result(USABLE)),  # thinking-only message, then the answer
    (_asst([THINK, TXT(USABLE)]), _result(USABLE)),  # thinking and answer in one message
    (_asst([{"type": "redacted_thinking", "data": "x"}]), _asst([TXT(USABLE)]), _result(USABLE)),
    (_asst([THINK]), _asst([THINK]), _asst([TXT(USABLE)]), _result(USABLE)),
    (_asst([THINK]), _result(USABLE)),  # thinking only, no text block: the result text is the one answer
    (_asst([]), _asst([TXT(USABLE)]), _result()),  # no result text: the one text block
])
def test_thinking_only_blocks_are_not_answers(tmp_path, shot, objs):
    r = Run(tmp_path, _stream(*objs))
    r.send(decide(7, shot))
    assert r.read_line(15) == {"decision": 7, "frames": F12, "say": "Wait."}
    r.bye()


@pytest.mark.parametrize("block", [
    {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}},
    {"type": "server_tool_use", "id": "t1", "name": "web_search", "input": {}},
    {"type": "mystery"},
    "plain string block",
])
def test_non_answer_blocks_fail_the_call_even_before_a_valid_plan(tmp_path, shot, block):
    r = Run(tmp_path, _stream(_asst([block]), _asst([TXT(USABLE)]), _result(USABLE)), timeout_s=3)
    r.send(decide(7, shot))
    assert r.read_line(4.5) is None  # no answer is chosen: the decision fails honestly
    r.bye()
    assert "CLI answer check failed" in r.stderr()


def test_answer_parts_unit():
    assert pl.answer_parts([THINK, TXT(""), TXT("x")]) == (["", "x"], None)
    assert pl.answer_parts([THINK]) == ([], None)
    assert pl.answer_parts(None) == ([], None)
    assert pl.answer_parts("") == ([""], None)
    assert pl.answer_parts([{"type": "text", "text": 5}]) == ([""], None)
    assert pl.answer_parts([{"type": "tool_use"}])[1]
    assert pl.answer_parts({"type": "text"})[1]


# ============================ third review: cleanup cannot lose a launch handle under repeated cancellation
def test_repeated_cancel_during_launch_never_loses_the_handle(tmp_path, monkeypatch):
    import threading
    bindir = fake_cli(tmp_path, SLEEPER)
    monkeypatch.setenv("PATH", f"{bindir}:{os.environ['PATH']}")
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(pl, "_CLOSING", False)
    pl._LIVE.clear()
    real_popen = subprocess.Popen
    entered, procs = threading.Event(), []

    class SlowPopen(real_popen):
        def __init__(self, *a, **kw):
            entered.set()
            time.sleep(0.6)  # cancellations pile up while the launch is in progress
            super().__init__(*a, **kw)
            procs.append(self)
    monkeypatch.setattr(pl.subprocess, "Popen", SlowPopen)
    call, out = pl.ModelCall([{"type": "text", "text": "x"}]), {}
    runner = threading.Thread(target=lambda: out.update(call.run(time.monotonic() + 20)))
    runner.start()
    try:
        assert entered.wait(5)
        stop = threading.Event()

        def hammer():
            while not stop.is_set():
                call.cancel()
        hs = [threading.Thread(target=hammer) for _ in range(4)]
        for h in hs:
            h.start()
        for _ in range(5):
            pl.cancel_all_calls()
        runner.join(10)
        stop.set()
        for h in hs:
            h.join(5)
        assert out == {"kind": "cancelled"}
        assert len(procs) == 1 and procs[0].wait(5) == -signal.SIGKILL
        with pytest.raises(ProcessLookupError):
            os.killpg(procs[0].pid, 0)  # nothing of its group is left
        assert call not in pl._LIVE
        assert pl.ModelCall([]).run(time.monotonic() + 5) == {"kind": "cancelled"}  # closed: nothing starts
        assert len(procs) == 1
    finally:
        pl._LIVE.clear()


PID_SLEEPER = """
with open(D + "/pids", "a") as f:
    f.write(str(os.getpid()) + " " + str("Decision 6 " in prompt) + "\\n")
time.sleep(60)
"""


def test_superseding_decides_bye_and_repeated_sigterm_leave_no_cli(tmp_path):
    shots = [make_png(tmp_path / f"{n:06d}.png") for n in range(1, 7)]
    r = Run(tmp_path, PID_SLEEPER)
    for n in range(1, 7):  # each new decide cancels the previous decision's call
        r.send(decide(n, shots[n - 1]))
        time.sleep(0.1)
    pids_file = tmp_path / "pids"
    for _ in range(200):
        if pids_file.exists() and "True" in pids_file.read_text():
            break
        time.sleep(0.05)
    rows = [ln.split() for ln in pids_file.read_text().splitlines()]
    assert any(flag == "True" for _, flag in rows), "the last decision's CLI never started"
    r.send('{"type": "bye"}\n')
    for _ in range(3):  # bye, then the referee's group SIGTERM, repeated
        try:
            os.killpg(r.p.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):  # already exited (macOS: EPERM for a zombie-only group)
            break
        time.sleep(0.02)
    r.p.wait(10)
    r.err.close()
    for pid, _ in rows:
        assert _gone(int(pid)), f"model CLI {pid} survived"
    assert r.p.stdout.read() == b""  # no reply was ever sent


# ================================ third review: (2) no generic "limit" fallback; local limits are never usage_limit
LOCAL_LIMITS = [
    "You have hit your file size limit", "You have reached your upload size limit",
    "You've hit your file size limit", "You've reached your upload size limit",
    "You've hit your file size limit · max 30 MB", "You've reached your upload size limit · try a smaller image",
    "You’ve hit your attachment limit", "You've hit your image limit · 20 per request",
    "You've hit your output token limit", "You've reached your context limit", "You've hit your fast limit",
    "You've hit your limits", "You've hit your weekly limitless plan", "File size limit exceeded",
    "You've reached your Fable limit", "Request exceeds the size limit (413)",
]


@pytest.mark.parametrize("text", LOCAL_LIMITS)
def test_local_size_limits_are_never_a_usage_limit(text):
    for codes in ([], ["unknown"]):
        assert pl.classify_error(text, "", codes, [], 1)["kind"] == "error"
        assert pl.classify_error("", text, codes, [], 1)["kind"] == "error"


@pytest.mark.parametrize("text", [
    "You've hit your limit · resets 5pm (America/New_York)", "You've hit your limit",
    "You've hit your session limit", "You've hit your 5-hour limit · resets 3am",
    "You've hit your weekly limit · resets Dec 9, 4pm", "You've hit your Opus limit · resets Mon 10am",
    "You've hit your Sonnet limit", "You've hit your usage credit limit · resets 1am",
    "You've hit your monthly spend limit.", "You've hit your monthly spend limit · /usage-credits to raise it",
    "You’ve hit your monthly spend limit.", "You're out of usage credits. /model to switch models.",
    "You're out of usage credits", "Your org is out of usage · contact your admin",
    "Your organization is out of usage credits. Contact your admin to add more.",
    "Claude AI usage limit reached|1796720400", "API Error: 429 {\"type\":\"error\"}",
])
def test_actual_account_limit_diagnostics_are_usage_limit(text):
    assert pl.classify_error(text, "", [], [], 1)["kind"] == "usage_limit"
    assert pl.classify_error("", text, [], [], 1)["kind"] == "usage_limit"


@pytest.mark.parametrize("codes, statuses", [
    (["rate_limit"], []), (["rate_limit_error"], []), (["billing_error"], []), ([], [429]),
])
def test_structured_account_limit_is_usage_limit_whatever_the_text(codes, statuses):
    for text in ("You've hit your file size limit", "", "anything"):
        assert pl.classify_error(text, "", codes, statuses, 1)["kind"] == "usage_limit"


@pytest.mark.parametrize("codes, statuses", [
    (["invalid_request"], []), (["request_too_large"], [413]), (["overloaded_error"], [529]),
    (["server_error"], [500]), ([], [400]), (["max_output_tokens"], []),
])
def test_known_unrelated_structured_error_stays_conclusive(codes, statuses):
    for text in ("You've hit your limit · resets 5pm", "You've hit your weekly limit", "Not logged in · Please run /login"):
        assert pl.classify_error(text, "", codes, statuses, 1, ["rate_limit"])["kind"] == "error"
    # a rejected rate_limit_event is advisory: it never overrides the call's own unrelated error
    assert pl.classify_error("", "", codes, statuses, 1, ["rate_limit"])["kind"] == "error"


def test_rejected_rate_limit_event_alone_is_usage_limit():
    assert pl.classify_error("", "", [], [], 1, ["rate_limit"])["kind"] == "usage_limit"
    assert pl.classify_error("", "", ["unknown"], [], 1, ["rate_limit"])["kind"] == "usage_limit"


def test_local_file_size_limit_end_to_end_is_not_down(tmp_path, shot):
    body = """
init()
emit({"type": "result", "subtype": "success", "is_error": True, "result": "You have hit your file size limit"})
sys.stderr.write("You've reached your upload size limit\\n")
sys.exit(1)
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(3, shot))
    assert r.read_line(4.5) is None  # an honest failure, never a down signal
    r.bye()
    assert "CALLS=1 error" in r.stderr()


@pytest.mark.parametrize("body, expect", [
    ('init()\nemit({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}})\n'
     'emit({"type": "result", "subtype": "success", "is_error": True, "result": "x"})\nsys.exit(1)', "usage_limit"),
    ('init()\nemit({"type": "result", "subtype": "success", "is_error": True, '
     '"result": "You\'ve hit your weekly limit · resets Dec 9, 4pm"})\nsys.exit(1)', "usage_limit"),
])
def test_actual_account_limit_end_to_end_signals_down(tmp_path, shot, body, expect):
    r = Run(tmp_path, body)
    r.send(decide(3, shot))
    assert r.read_line(15) == {"decision": 3, "error": expect}
    r.bye()


def test_rate_limit_event_with_unrelated_error_end_to_end_is_not_down(tmp_path, shot):
    body = """
init()
emit({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}})
emit({"type": "result", "subtype": "success", "is_error": True, "result": "x", "api_error_type": "overloaded_error",
      "api_error_status": 529})
sys.exit(1)
"""
    r = Run(tmp_path, body, timeout_s=3)
    r.send(decide(3, shot))
    assert r.read_line(4.5) is None
    r.bye()
