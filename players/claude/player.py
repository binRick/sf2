# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""SF2 player: every 12-frame button block is chosen by claude-opus-5-5 (low effort) through the `claude` CLI.

Protocol (RULES.md section 3): JSON lines on stdin/stdout. Only `decide` gets a reply. stdout carries replies only;
everything else (our logs, the CLI's stderr) goes to stderr.

Per decision the model receives, on the CLI's stdin as one stream-json user message (never on the command line):
  * the fixed prompt (prompt.md, as the system prompt file; same text every time),
  * the current screenshot, scaled up 3x (nearest neighbour, nothing drawn on it). It is required: if it cannot be
    read, the model is not asked and nothing is sent (the referee counts the decision as late),
  * the previous decision's screenshot, scaled 2x (history), when this process saw one,
  * the referee's facts as plain numbers in one fixed template, dx and |dx| and deltas from plain arithmetic, and a
    fixed-size window of this process's own past turns (facts, the buttons it sent, its sentence).

Exactly ONE model call per decision; there are no retries. The CLI runs with an allowlisted environment (subscription
login only), every tool switched off, and its reported identity is checked: the init message must name the designated
model with an explicitly empty tool list, and every assistant message and the result's model usage must name that
model. Any mismatch rejects the answer (nothing is sent). The model's ONE answer is its first explicit text block,
even an empty one (thinking blocks are not answers); a second text block, or a result text other than it, makes the
call's answer unusable, never replaced. That text must be one strict JSON value (parsed bare first; only if that
fails, a single code fence enclosing the whole text may be removed); several objects, fences or answer texts, prose
around the JSON, duplicate keys or NaN/Infinity anywhere make it unusable. It is passed on unchanged: a usable one as
{"decision", "frames", "say"}, an unusable single object with the model's own "frames"/"say" values exactly as it gave
them, anything else as its raw text, so the referee counts it as broken. Code never selects between answers, and
never adds, drops, pads, reorders or fixes buttons.
A down signal is sent only for a structured CLI login/limit error or an exact, anchored CLI account-limit/login
diagnostic (no generic "... limit" text), and never when a known unrelated structured error (invalid request,
overload, ...) was reported.
Stop signals only wake the main loop, which then runs the same synchronized shutdown as bye.
"""
import base64
import json
import os
import re
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
import unicodedata
import zlib
from collections import deque
from pathlib import Path

import pngscale

HERE = Path(__file__).resolve().parent
PROMPT_FILE = HERE / "prompt.md"
CLI_CWD = HERE / ".cwd"
MODEL = "claude-opus-5-5"
EFFORT = "low"
CLI_FALLBACK_PATH = "/Users/Shared/sf2-assets/bin/claude"
CLI_ARGS = [
    "-p", "--model", MODEL, "--effort", EFFORT,
    "--tools", "",  # no tools for match calls (RULES.md section 7); checked again in the CLI's init message
    "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
    "--no-session-persistence", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
    "--system-prompt-file", str(PROMPT_FILE),
]
BUTTONS = ("up", "down", "left", "right", "LP", "MP", "HP", "LK", "MK", "HK")
HISTORY_TURNS = 6
CURRENT_SCALE = 3
PREVIOUS_SCALE = 2
SAFETY_S = 1.0  # stop the model this long before the referee's deadline
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# The CLI's environment is built from this allowlist only: no API key, auth token, base URL, provider switch
# (Bedrock/Vertex/Foundry), model or effort override, proxy, or this build session's own Claude Code variables can
# reach it. Login is the account's Claude Code subscription login (CLAUDE_CODE_OAUTH_TOKEN, or the login under HOME).
ENV_ALLOW = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL", "LC_CTYPE", "TZ",
             "CLAUDE_CODE_OAUTH_TOKEN")
ENV_FIXED = {"DISABLE_AUTOUPDATER": "1"}


def cli_env(src=None) -> dict:
    src = os.environ if src is None else src
    env = {k: src[k] for k in ENV_ALLOW if k in src}
    env.update(ENV_FIXED)
    return env


# Down classification. Structured fields first; else only exact CLI diagnostics, matched against a whole stripped
# line, anchored at both ends. Numbers are matched as whole tokens, so 14290 is never 429. Anything else (including
# texts that merely mention oauth, credentials or a reset time) is a plain error: the decision just fails.
AUTH_STATUS = {401, 403}
LIMIT_STATUS = {429}
# The CLI's own error enum (assistant message "error"; claude 2.1.337) and the API's error types (result
# "api_error_type"). overloaded, server_error, invalid_request, model_not_found, unknown, ... are not login or
# limit problems: those decisions just fail.
AUTH_CODES = {"authentication_failed", "oauth_org_not_allowed", "account_on_hold", "verification_required",
              "authentication_error", "permission_error"}
LIMIT_CODES = {"rate_limit", "billing_error", "rate_limit_error"}
# Known structured errors that are NOT login or limit problems. When one is reported (and no structured login/limit
# field is), the decision just fails: the textual fallback below is not consulted, so e.g. an invalid_request about
# the output-token limit can never be read as a usage limit.
UNRELATED_CODES = {"invalid_request", "invalid_request_error", "max_output_tokens", "request_too_large",
                   "model_not_found", "not_found_error", "server_error", "api_error", "overloaded",
                   "overloaded_error", "timeout_error"}
UNRELATED_STATUS = {400, 404, 408, 409, 413, 422, 500, 502, 503, 504, 529}
# Exact CLI diagnostics (strings of claude 2.1.337), each matched against one whole stripped line. The account-limit
# names are the CLI's own fixed set (its rateLimitType -> limitName map: 5-hour, weekly, Opus, Sonnet, Fable, usage
# credit; plus the plain "limit", session and spend-cap lines). There is NO generic "You've hit/reached your ...
# limit" line: a file size, upload, attachment, token, output or context limit never matches.
_ACCOUNT_LIMITS = ("limit", "session limit", "5-hour limit", "weekly limit", "Opus limit", "Sonnet limit",
                   "Fable limit", "usage credit limit", "monthly limit", "monthly spend limit",
                   "channel's monthly spend limit")
_ACCOUNT_LIMIT = "(?:" + "|".join(re.escape(n) for n in _ACCOUNT_LIMITS) + ")"
AUTH_LINES = [re.compile(p) for p in (
    r"Not logged in · Please run /login",
    r"Not logged in · Run /status for details",
    r"Authentication required · Sign in again to continue",
    r"Invalid API key · (?:Please run /login|Fix external API key)",
    r"Invalid auth token · Fix external auth token",
    r"OAuth token has expired\. Please obtain a new token or refresh your existing token\.",
    r"(?:Failed to authenticate\. )?API Error: 40[13](?![0-9]) .*",
)]
LIMIT_LINES = [re.compile(p) for p in (
    r"Claude AI usage limit reached\|[0-9]+",
    r"You[’']ve hit your " + _ACCOUNT_LIMIT + r"(?:\.| · .*|\. .*)?",
    r"You[’']re out of usage credits(?:\.| · .*|\. .*)?",
    r"Your org is out of usage · .*",
    r"Your organization is out of usage credits(?: for Claude Code)?(?:\.| · .*|\. .*)?",
    r"API Error: 429(?![0-9]) .*",
)]

# ---------------------------------------------------------------------------------------------------------- output
# The protocol channel is a private copy of the original stdout; fd 1 then points at stderr, so nothing else (a
# stray print, a library warning) can ever reach the referee's protocol stream.
_PROTO = None
_PROTO_LOCK = threading.Lock()


def take_stdout() -> None:
    global _PROTO
    _PROTO = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)
    sys.stdout = sys.stderr


def log(msg: str) -> None:
    try:
        sys.stderr.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


def send_line(obj: dict) -> None:
    line = json.dumps(obj)  # ASCII escapes: always encodable
    with _PROTO_LOCK:
        _PROTO.write(line + "\n")
        _PROTO.flush()


# ------------------------------------------------------------------------------------------------- checks (no fixes)
SENTENCE_ENDS = set(".!?…‽。！？｡")
LINE_BREAKS = set(map(chr, (0x0A, 0x0B, 0x0C, 0x0D, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029)))


def _closes(c: str) -> bool:
    return c in "'\"" or unicodedata.category(c) in ("Pe", "Pi", "Pf")


def problem_with(obj) -> str | None:
    """Why the model's object would be refused by the referee (RULES.md section 5), or None. Used only to choose
    between the two reply shapes and for the log; nothing is ever changed in the model's answer and the model is
    never asked again."""
    if not isinstance(obj, dict):
        return "the answer is not a JSON object"
    frames, say = obj.get("frames"), obj.get("say")
    if not isinstance(frames, list):
        return "\"frames\" is missing or not a list"
    if len(frames) != 12:
        return f"\"frames\" has {len(frames)} entries instead of exactly 12"
    for i, e in enumerate(frames):
        if not isinstance(e, list) or not all(isinstance(b, str) for b in e):
            return f"frame {i + 1} is not a list of button names"
        bad = [b for b in e if b not in BUTTONS]
        if bad:
            return f"frame {i + 1} has unknown button names {bad}"
        if {"left", "right"} <= set(e) or {"up", "down"} <= set(e):
            return f"frame {i + 1} holds opposite directions together"
    if not isinstance(say, str):
        return "\"say\" is missing or not a string"
    if all(c.isspace() for c in say):
        return "\"say\" is empty"
    if len(say) > 200:
        return "\"say\" is longer than 200 characters"
    if any(c in LINE_BREAKS for c in say):
        return "\"say\" has a line break"
    try:
        say.encode("utf-8")
    except UnicodeEncodeError:
        return "\"say\" has an invalid character"
    i, n = 0, len(say)
    while i < n:
        if say[i] in SENTENCE_ENDS:
            j = i + 1
            while j < n and _closes(say[j]):
                j += 1
            k = j
            while k < n and say[k].isspace():
                k += 1
            if j < k < n:
                return "\"say\" has more than one sentence"
            i = j
        else:
            i += 1
    return None


JSON_WS = " \t\r\n"  # RFC 8259 white space
# One code fence around the whole answer: ``` or ```json (any info word), the JSON, then ```.
_FENCED = re.compile(r"\A```[A-Za-z0-9_+-]*[ \t]*\r?\n(.*)```\Z", re.S)
_FENCED_INLINE = re.compile(r"\A```(.*)```\Z", re.S)


class NotOneAnswer(ValueError):
    pass


def _no_constant(name: str):
    raise NotOneAnswer(f"non-JSON constant {name}")


def _finite_float(token: str) -> float:
    v = float(token)
    if v != v or v in (float("inf"), float("-inf")):
        raise NotOneAnswer(f"non-finite number {token[:40]}")
    return v


def _unique_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        dup = sorted({k for k in keys if keys.count(k) > 1})
        raise NotOneAnswer(f"duplicate keys {dup[:5]}")  # two values for one key: two competing answers
    return dict(pairs)


# RFC 8259 integers have no length limit (RULES.md section 3 reads them exactly): without this, Python refuses to
# parse (or to json.dumps) one of more than 4300 digits, so valid JSON would be wrongly called unusable.
sys.set_int_max_str_digits(0)


def strict_loads(s: str):
    """RFC 8259 JSON, one value only: no NaN/Infinity/-Infinity (or a number that overflows to infinity, as 1e999,
    -1E400) anywhere, no duplicate keys at any level, nothing before or after the value, no nesting too deep to
    parse. Integers of any length are read exactly."""
    try:
        return json.loads(s, parse_constant=_no_constant, parse_float=_finite_float, object_pairs_hook=_unique_keys)
    except RecursionError as e:
        raise NotOneAnswer("JSON nested too deeply") from e


def parse_answer(text: str):
    """The model's ONE answer: (value, None), or (None, why it is not one unambiguous JSON value).

    1. The whole text (JSON white space around it allowed) is parsed as one strict JSON value first. Backticks
       inside its strings (a `say` quoting ```) are ordinary characters of that value; nothing is searched for them.
    2. Only if that fails, and the whole text is wrapped in one code fence (it starts with ``` and ends with ```),
       that single outer wrapper is removed and what it encloses must be one strict JSON value. No inner fence is
       unwrapped and no fence is ever counted, chosen or searched for.
    There is no search for a {...} span inside prose, and never a choice between several objects, fences or plans:
    two of anything is not one value, so it is unusable and the raw text is sent as it is. Format conversion only."""
    if not isinstance(text, str):
        return None, "no answer text"
    t = text.strip(JSON_WS)
    try:
        return strict_loads(t), None
    except (ValueError, NotOneAnswer) as e:  # JSONDecodeError is a ValueError
        bare = str(e)[:120]
    if not t.startswith("```"):
        if "```" in t:
            return None, f"not one strict JSON value ({bare}); text outside a code fence"
        return None, f"not one strict JSON value ({bare})"
    m = _FENCED.match(t) or _FENCED_INLINE.match(t)
    if m is None:
        return None, "no single code fence enclosing the whole answer"
    try:
        return strict_loads(m.group(1).strip(JSON_WS)), None
    except (ValueError, NotOneAnswer) as e:
        return None, f"not one strict JSON value inside the code fence ({str(e)[:120]})"


def reply_for(n: int, text: str, competing: bool = False) -> tuple[dict, str | None]:
    """The reply line for the model's one answer, and why it is unusable (None if usable). Format conversion only:
    a usable answer becomes {"decision", "frames", "say"}. An unusable but unambiguous JSON object keeps the model's
    own "frames" and "say" values exactly as given (no other keys of the model's object are passed on, so it can
    never look like a down signal). Anything else (invalid or non-strict JSON, several objects or fences, prose
    around the JSON, several answer texts from the CLI: `competing`) carries the model's raw text, so the referee
    counts it as broken."""
    if competing:
        return {"decision": n, "model_text": text}, "the CLI returned several answer texts"
    obj, why = parse_answer(text)
    if why is not None:
        return {"decision": n, "model_text": text}, why
    reason = problem_with(obj)
    if reason is None:
        return {"decision": n, "frames": obj["frames"], "say": obj["say"]}, None
    reply = {"decision": n}
    if isinstance(obj, dict):
        for k in ("frames", "say"):
            if k in obj:
                reply[k] = obj[k]
    if len(reply) == 1:
        reply["model_text"] = text
    return reply, reason


# ------------------------------------------------------------------------------------------------------- prompt text
def summarize_frames(frames) -> str:
    """Run-length text of a button block this player sent: 'down x1, down+right x1, right+HP x1, none x9'."""
    if not isinstance(frames, list):
        return "(none)"
    parts, prev, count = [], None, 0
    for e in frames:
        key = "+".join(e) if isinstance(e, list) and e else "none"
        if key == prev:
            count += 1
        else:
            if prev is not None:
                parts.append(f"{prev} x{count}")
            prev, count = key, 1
    if prev is not None:
        parts.append(f"{prev} x{count}")
    return ", ".join(parts)


def fighter_line(f: dict) -> str:
    return (f"health {f.get('health')}, x {f.get('x')}, y {f.get('y')}, rounds won {f.get('rounds_won')}, "
            f"character {f.get('character')}")


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _diff(a, b):
    a, b = _num(a), _num(b)
    return None if a is None or b is None else a - b


def _signed(v) -> str:
    return "?" if v is None else f"{v:+d}"


def _abs(v) -> str:
    return "?" if v is None else str(abs(v))


def facts_text(msg: dict, prev: dict | None) -> str:
    """The facts in one fixed template: numbers and the referee's own words only, never a label chosen by value."""
    side = msg.get("side")
    facts = msg.get("facts") or {}
    me_key, opp_key = ("p1", "p2") if side == "P1" else ("p2", "p1")
    me, opp = facts.get(me_key) or {}, facts.get(opp_key) or {}
    dx = _diff(opp.get("x"), me.get("x"))
    lines = [
        f"Decision {msg.get('decision')} (game {msg.get('game_id')}, round {msg.get('round')}). "
        f"You are {side}, playing {str(msg.get('character')).upper()}. Phase: {facts.get('phase')}. "
        f"Timer: {facts.get('timer')}.",
        f"You ({side}): {fighter_line(me)}.",
        f"Opponent ({'P2' if side == 'P1' else 'P1'}): {fighter_line(opp)}.",
        f"dx = opponent x - your x = {_signed(dx)}; |dx| = {_abs(dx)}.",
    ]
    if prev is not None:
        pf = prev.get("facts") or {}
        pme, popp = pf.get(me_key) or {}, pf.get(opp_key) or {}
        lines.append(
            f"Change since decision {prev.get('decision')}: your health {_signed(_diff(me.get('health'), pme.get('health')))}, "
            f"x {_signed(_diff(me.get('x'), pme.get('x')))}, y {_signed(_diff(me.get('y'), pme.get('y')))}; "
            f"opponent health {_signed(_diff(opp.get('health'), popp.get('health')))}, "
            f"x {_signed(_diff(opp.get('x'), popp.get('x')))}, y {_signed(_diff(opp.get('y'), popp.get('y')))}.")
    return "\n".join(lines)


def history_text(history, side: str) -> str:
    """This process's own past turns: the facts it was given and what it sent (its own reply, run-length written)."""
    if not history:
        return "Your recent turns: none yet in this process."
    me_key, opp_key = ("p1", "p2") if side == "P1" else ("p2", "p1")
    rows = ["Your recent turns (oldest first):"]
    for h in history:
        f = h["facts"] or {}
        me, opp = f.get(me_key) or {}, f.get(opp_key) or {}
        if h["valid"]:
            sent = f'you sent: {summarize_frames(h["frames"])}; said "{h["say"]}"'
        elif h["sent"]:
            sent = "your answer could not be used, so no buttons ran"
        else:
            sent = "no answer was sent, so no buttons ran"
        rows.append(f"- decision {h['decision']} round {h['round']} timer {f.get('timer')}: you hp {me.get('health')} "
                    f"x {me.get('x')} y {me.get('y')}; opponent hp {opp.get('health')} x {opp.get('x')} "
                    f"y {opp.get('y')}; {sent}")
    return "\n".join(rows)


def image_block(png: bytes) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                        "data": base64.b64encode(png).decode("ascii")}}


def read_png(path) -> bytes | None:
    """The screenshot's bytes, or None if it is missing, unreadable or not a PNG."""
    if not isinstance(path, str) or not path:
        log(f"no screenshot path: {path!r}")
        return None
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        log(f"cannot read screenshot {path}: {e}")
        return None
    if not data.startswith(PNG_SIGNATURE):
        log(f"screenshot {path} is not a PNG ({len(data)} bytes)")
        return None
    return data


def scaled(data: bytes, factor: int, path: str) -> bytes:
    """Nearest-neighbour upscale (resize only); the original bytes if the scaler cannot read this PNG."""
    try:
        return pngscale.upscale(data, factor)
    except (pngscale.PngError, ValueError, zlib.error) as e:
        log(f"cannot scale {path}: {e}; sending it unscaled")
        return data


class NoScreenshot(Exception):
    pass


def build_content(msg: dict, prev: dict | None, history) -> list[dict]:
    """The user message. Raises NoScreenshot when the current screenshot cannot be read: no decision without it."""
    cur = read_png(msg.get("screenshot"))
    if cur is None:
        raise NoScreenshot(str(msg.get("screenshot")))
    blocks = [{"type": "text", "text": facts_text(msg, prev) + "\n\n" + history_text(history, msg.get("side"))},
              {"type": "text", "text": f"Current screenshot (decision {msg.get('decision')}):"},
              image_block(scaled(cur, CURRENT_SCALE, msg["screenshot"]))]
    if prev is not None and prev.get("screenshot"):
        old = read_png(prev["screenshot"])
        if old is not None:
            blocks.append({"type": "text", "text": f"Previous screenshot (decision {prev.get('decision')}):"})
            blocks.append(image_block(scaled(old, PREVIOUS_SCALE, prev["screenshot"])))
    blocks.append({"type": "text", "text": "Choose your 12 frames now. Reply with the JSON object only."})
    return blocks


# ------------------------------------------------------------------------------------------------------ model calls
_LIVE: set = set()  # every ModelCall whose CLI may still be running (killed on bye, stdin close and SIGTERM)
_LIVE_LOCK = threading.Lock()
_CLOSING = False  # set once, under _LIVE_LOCK, by cancel_all_calls: from then on no CLI is ever started


def cancel_all_calls() -> int:
    """Stop for good: no new CLI can start after this, and every registered call is cancelled. A call that is
    inside Popen right now holds its own lock until Popen has returned and published the process handle, so
    cancel() waits for that handle and then kills the CLI's whole process group. Returns how many calls it cancelled.
    Never called from a signal handler."""
    global _CLOSING
    with _LIVE_LOCK:
        _CLOSING = True
        calls = list(_LIVE)
    for c in calls:
        c.cancel()
    return len(calls)


class ModelCall:
    """One `claude -p` run. The prompt goes through stdin as stream-json; the CLI runs in its own process group so
    cancel() can kill it and anything it started (the referee's signals to our group do not reach it, so we do)."""

    def __init__(self, content: list[dict]):
        self.content = content
        self.proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._cancelled = False

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            p = self.proc
        if p is not None:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                pass

    def run(self, deadline: float) -> dict:
        """{'kind': 'text'|'auth'|'usage_limit'|'error'|'timeout'|'cancelled', 'text': ..., 'detail': ...}"""
        with _LIVE_LOCK:
            if _CLOSING:
                return {"kind": "cancelled"}
            _LIVE.add(self)  # registered before it can launch, so a shutdown always finds it
        try:
            return self._run(deadline)
        finally:
            self.cancel()  # the CLI exits by itself after its result; this makes sure nothing of its group is left
            with _LIVE_LOCK:
                _LIVE.discard(self)

    def _run(self, deadline: float) -> dict:
        cli = shutil.which("claude", path=cli_env().get("PATH")) or CLI_FALLBACK_PATH
        CLI_CWD.mkdir(exist_ok=True)
        msg = {"type": "user", "message": {"role": "user", "content": self.content}}
        payload = (json.dumps(msg) + "\n").encode()
        with self._lock:
            if self._cancelled:
                return {"kind": "cancelled"}
            try:
                self.proc = subprocess.Popen([cli, *CLI_ARGS], cwd=CLI_CWD, stdin=subprocess.PIPE,
                                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=cli_env(),
                                             start_new_session=True)
            except OSError as e:
                return {"kind": "error", "detail": f"cannot start CLI: {e}"}
        p = self.proc
        err_chunks: list[bytes] = []
        t_err = threading.Thread(target=lambda: err_chunks.append(p.stderr.read()), daemon=True)
        t_err.start()
        try:
            p.stdin.write(payload)
            p.stdin.close()
        except OSError as e:
            log(f"writing to CLI failed: {e}")
        buf, result, init, texts, mismatch = b"", None, None, [], None
        codes: list[str] = []  # structured error codes the CLI reported (assistant "error", result api_error_type)
        statuses: list[int] = []  # structured HTTP statuses of API errors (assistant and result api_error_status)
        error_texts: list[str] = []  # text of the CLI's own API-error messages (never an answer)
        events: list[str] = []  # rate_limit_event rejections (advisory, weaker than the call's own error fields)
        stream_bad = None  # why the model's assistant content is not one plain answer (tool use, unknown block)
        api_error_seen = False
        fd = p.stdout.fileno()
        while result is None and mismatch is None and stream_bad is None:
            left = deadline - time.monotonic()
            if self._cancelled:
                return {"kind": "cancelled"}
            if left <= 0:
                return {"kind": "timeout"}
            ready, _, _ = select.select([fd], [], [], min(left, 0.1))
            if not ready:
                continue
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            buf += chunk
            while b"\n" in buf and result is None and mismatch is None and stream_bad is None:
                line, buf = buf.split(b"\n", 1)
                try:
                    o = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(o, dict):
                    continue
                t = o.get("type")
                if t == "system" and o.get("subtype") == "init":
                    init = o
                    mismatch = init_mismatch(o)
                    _note_identity(o, mismatch)
                elif t == "assistant":
                    m = o.get("message") if isinstance(o.get("message"), dict) else {}
                    if o.get("error") or o.get("is_api_error_message"):
                        # The CLI's own API-error message (before or after init): its structured fields go to the
                        # down classifier; its text is never an answer, and the call can no longer be playable.
                        api_error_seen = True
                        if isinstance(o.get("error"), str):
                            codes.append(o["error"])
                        for st in (o.get("api_error_status"), m.get("api_error_status")):
                            if isinstance(st, int) and not isinstance(st, bool):
                                statuses.append(st)
                        error_texts.extend(c.get("text", "") for c in m.get("content") or []
                                           if isinstance(c, dict) and c.get("type") == "text")
                    elif init is None:
                        mismatch = "assistant message before the CLI's init message"
                    elif m.get("model") != MODEL:
                        mismatch = f"assistant message from model {m.get('model')!r}"
                    else:
                        parts, unreadable = answer_parts(m.get("content"))
                        texts.extend(parts)
                        if unreadable is not None:
                            stream_bad = unreadable
                elif t == "rate_limit_event":
                    info = o.get("rate_limit_info") or {}
                    if isinstance(info, dict) and info.get("status") == "rejected":
                        events.append("rate_limit")  # advisory: used only if the call then fails without a cause
                elif t == "result":
                    if init is None and not _is_failure(o):
                        mismatch = "result message before the CLI's init message"
                    else:
                        result = o  # a failure result is classified even without init: it can never be played
        if mismatch is not None:
            self.cancel()
            return {"kind": "error", "detail": f"CLI identity check failed: {mismatch}"}
        if stream_bad is not None:
            self.cancel()
            return {"kind": "error", "detail": f"CLI answer check failed: {stream_bad}"}
        try:
            p.wait(timeout=max(0.05, min(2.0, deadline - time.monotonic())))
        except subprocess.TimeoutExpired:
            self.cancel()
        t_err.join(0.2)
        stderr_text = b"".join(err_chunks).decode("utf-8", "replace")
        if stderr_text.strip():
            log(f"CLI stderr: {stderr_text.strip()[:500]}")
        if result is None or _is_failure(result) or api_error_seen or init is None:
            r = result or {}
            st = r.get("api_error_status")
            if isinstance(st, int) and not isinstance(st, bool):
                statuses.append(st)
            if isinstance(r.get("api_error_type"), str):
                codes.append(r["api_error_type"])
            text = r.get("result") if isinstance(r.get("result"), str) else ""
            text = "\n".join([*error_texts, text])
            return classify_error(text, stderr_text, codes, statuses, p.returncode, events)
        bad = result_mismatch(result)
        if bad is not None:
            return {"kind": "error", "detail": f"CLI identity check failed: {bad}"}
        # The model's ONE answer text: its first explicit text block, empty or not. Several text blocks (an empty
        # first one included), or a result text other than that block, are never joined into, or replaced by, a
        # later one: they are sent raw together as one unusable answer. Only when the stream had no text block at
        # all (thinking only) is the result text the one answer.
        final = result.get("result")
        if len(texts) > 1 or (len(texts) == 1 and isinstance(final, str) and final != texts[0]):
            seen = texts + ([final] if isinstance(final, str) and final not in texts else [])
            return {"kind": "text", "text": "\n\n".join(seen), "competing": True,
                    "api_ms": result.get("duration_api_ms")}
        text = texts[0] if texts else (final if isinstance(final, str) else "")
        return {"kind": "text", "text": text, "competing": False, "api_ms": result.get("duration_api_ms")}


_IDENTITY_LOGGED = False


def _note_identity(init: dict, mismatch: str | None) -> None:
    """Log the CLI's verified identity once per process (evidence in the game's log)."""
    global _IDENTITY_LOGGED
    if mismatch is None and not _IDENTITY_LOGGED:
        _IDENTITY_LOGGED = True
        log(f"CLI init verified: version {init.get('claude_code_version')}, model {init.get('model')}, tools "
            f"{init.get('tools')}, mcp_servers {init.get('mcp_servers')}, apiKeySource {init.get('apiKeySource')}, "
            f"fast_mode_state {init.get('fast_mode_state')}; effort flag {EFFORT}")


THINKING_BLOCKS = ("thinking", "redacted_thinking")  # the model's reasoning: never an answer text


def answer_parts(content) -> tuple[list[str], str | None]:
    """Every explicit text block of one assistant message, in order, and why the message is not readable (or None).

    Each text block counts, even an empty one or one whose text is missing or not a string (counted as ""): an
    empty or unreadable first answer is still the first answer, so a later text can never take its place. Thinking
    blocks are skipped. A string content is one text block. Any other block (tool use while tools are off, an
    unknown type, a non-object) means the stream is not one plain answer."""
    if content is None:
        return [], None
    if isinstance(content, str):
        return [content], None
    if not isinstance(content, list):
        return [], f"assistant content of type {type(content).__name__}"
    parts = []
    for c in content:
        if not isinstance(c, dict):
            return parts, f"assistant content block {c!r:.60}"
        kind = c.get("type")
        if kind == "text":
            parts.append(c["text"] if isinstance(c.get("text"), str) else "")
        elif kind not in THINKING_BLOCKS:
            return parts, f"assistant content block of type {kind!r:.60}"
    return parts, None


def init_mismatch(init: dict) -> str | None:
    """Why the CLI's init message is not the designated, tool-less setup, or None."""
    if init.get("model") != MODEL:
        return f"init model {init.get('model')!r}, expected {MODEL!r}"
    if "tools" not in init or init.get("tools") != []:
        return f"init tools {init.get('tools', '<missing>')!r}, expected an explicit empty list"
    if init.get("mcp_servers"):
        return f"init mcp_servers {init.get('mcp_servers')!r}"
    if init.get("apiKeySource") not in (None, "none"):
        return f"init apiKeySource {init.get('apiKeySource')!r} (subscription login only)"
    if init.get("fast_mode_state") not in (None, "off"):
        return f"init fast_mode_state {init.get('fast_mode_state')!r}, expected off"
    return None


def result_mismatch(result: dict) -> str | None:
    """Why the result's model usage does not show the designated model alone, or None."""
    usage = result.get("modelUsage")
    if not isinstance(usage, dict) or not usage:
        return f"result modelUsage {usage!r}, expected {MODEL!r}"
    if set(usage) != {MODEL}:
        return f"result modelUsage models {sorted(usage)}, expected only {MODEL!r}"
    return None


def _is_failure(result: dict) -> bool:
    return bool(result.get("is_error")) or result.get("subtype") not in (None, "success")


def _lines(*texts) -> list[str]:
    return [ln.strip() for t in texts if t for ln in str(t).splitlines() if ln.strip()]


def classify_error(text: str, stderr_text: str, codes, statuses, returncode, events=()) -> dict:
    """auth / usage_limit only when the CLI reports a login or account limit problem. In order:
    1. the call's own structured fields: an integer HTTP status (401/403, 429) or the CLI/API error code;
    2. a known unrelated structured error (invalid request, overload, server error, ...) is conclusive: a plain error;
    3. a rejected rate_limit_event of the CLI's stream (advisory, so it never overrides 2);
    4. else only an exact account-limit or login diagnostic of the CLI, matched against a whole line. There is no
       generic "... limit" fallback: a file size, upload, token or context limit is never a usage limit.
    Anything else is a plain error, and the decision just fails (nothing is sent)."""
    detail = (f"rc={returncode} statuses={statuses} codes={codes} events={list(events or [])} "
              f"text={text.strip()[:300]!r} stderr={stderr_text.strip()[:200]!r}")
    statuses = {s for s in (statuses or []) if isinstance(s, int) and not isinstance(s, bool)}
    if statuses & AUTH_STATUS:
        return {"kind": "auth", "detail": detail}
    if statuses & LIMIT_STATUS:
        return {"kind": "usage_limit", "detail": detail}
    codes = {c for c in (codes or []) if isinstance(c, str)}
    if codes & AUTH_CODES:
        return {"kind": "auth", "detail": detail}
    if codes & LIMIT_CODES:
        return {"kind": "usage_limit", "detail": detail}
    # A known structured error that is not a login or limit problem (invalid request such as an output-token limit,
    # overload, server error, ...) is final: no text, whatever it says, can turn it into a down signal.
    if codes & UNRELATED_CODES or statuses & UNRELATED_STATUS:
        return {"kind": "error", "detail": detail}
    if {e for e in (events or []) if isinstance(e, str)} & LIMIT_CODES:
        return {"kind": "usage_limit", "detail": detail}
    for ln in _lines(text, stderr_text):
        if any(p.fullmatch(ln) for p in LIMIT_LINES):
            return {"kind": "usage_limit", "detail": detail}
        if any(p.fullmatch(ln) for p in AUTH_LINES):
            return {"kind": "auth", "detail": detail}
    return {"kind": "error", "detail": detail}


# --------------------------------------------------------------------------------------------------------- the player
class Player:
    def __init__(self):
        self.timeout_s = 20.0
        self.history: deque = deque(maxlen=HISTORY_TURNS)
        self.prev: dict | None = None  # the last decide message this process got (its screenshot is history)
        self.attempt: int | None = None  # the attempt the records above belong to
        self.lock = threading.Lock()
        self.current: int | None = None
        self.job: "Job | None" = None

    def hello(self, msg: dict) -> None:
        t = msg.get("answer_timeout_s")
        if isinstance(t, (int, float)) and not isinstance(t, bool) and t > 0:
            self.timeout_s = float(t)
        log(f"hello: {json.dumps(msg)}")

    def _enter_attempt(self, msg: dict) -> None:
        """On an attempt transition only: forget every record of a decision above last_retained_decision from an
        earlier attempt (RULES.md section 6). Records of the current attempt are never touched."""
        attempt = msg.get("attempt")
        if not isinstance(attempt, int) or isinstance(attempt, bool) or attempt == self.attempt:
            return
        keep = msg.get("last_retained_decision")
        if self.attempt is not None:
            keep = keep if isinstance(keep, int) and not isinstance(keep, bool) else 0
            dropped = [h["decision"] for h in self.history if h["decision"] > keep]
            self.history = deque((h for h in self.history if h["decision"] <= keep), maxlen=HISTORY_TURNS)
            if self.prev is not None and self.prev.get("decision", 0) > keep:
                self.prev = None
                dropped.append("previous screenshot")
            log(f"attempt {self.attempt} -> {attempt}: kept records up to decision {keep}, dropped {dropped}")
        self.attempt = attempt

    def decide(self, msg: dict, received: float) -> None:
        n = msg.get("decision")
        if not isinstance(n, int) or isinstance(n, bool):
            log(f"decide without an integer decision: {msg!r:.200}")
            return
        with self.lock:
            self._enter_attempt(msg)
            if self.job is not None:
                self.job.cancel()
            self.current = n
            prev = self.prev if self.prev is not None and self.prev.get("decision", 0) < n else None
            job = Job(self, msg, prev, list(self.history), received + self.timeout_s, self.attempt)
            self.job = job
            self.prev = {"decision": n, "round": msg.get("round"), "facts": msg.get("facts"),
                         "screenshot": msg.get("screenshot")}
        threading.Thread(target=job.run, daemon=True, name=f"decision-{n}").start()

    def reply(self, job: "Job", obj: dict) -> bool:
        with self.lock:
            if job.cancelled or self.current != job.n:
                return False
            send_line(obj)
            return True

    def remember(self, job: "Job", frames, say, sent: bool, valid: bool) -> None:
        with self.lock:
            if job.attempt != self.attempt:
                return
            self.history.append({"decision": job.n, "round": job.msg.get("round"), "facts": job.msg.get("facts"),
                                 "frames": frames, "say": say, "sent": sent, "valid": valid and sent})

    def shutdown(self) -> int:
        """Synchronized stop (main thread, never a signal handler): no reply is sent after this, no CLI starts
        after this, and every CLI that was started or is being started is killed with its process group."""
        with self.lock:
            self.current = None
            job = self.job
        n = cancel_all_calls()  # first: from here on no CLI can start, and calls in Popen are waited for and killed
        if job is not None:
            job.cancel()
        return n


class Job:
    def __init__(self, player: Player, msg: dict, prev: dict | None, history: list, deadline: float, attempt):
        self.player, self.msg, self.prev, self.history = player, msg, prev, history
        self.n = msg["decision"]
        self.deadline = deadline
        self.attempt = attempt
        self.cancelled = False
        self.call: ModelCall | None = None
        self._lock = threading.Lock()

    def cancel(self) -> None:
        with self._lock:
            self.cancelled = True
            call = self.call
        if call is not None:
            call.cancel()

    def run(self) -> None:
        t0 = time.monotonic()
        try:
            self._run(t0)
        except Exception as e:  # never let a thread die silently; the decision just goes unanswered
            log(f"decision {self.n}: internal error {type(e).__name__}: {e}")

    def _run(self, t0: float) -> None:
        try:
            content = build_content(self.msg, self.prev, self.history)
        except NoScreenshot as e:
            log(f"decision {self.n}: CALLS=0 no current screenshot ({e}); the model is not asked and nothing is sent")
            self.player.remember(self, None, None, False, False)
            return
        with self._lock:
            if self.cancelled:
                return
            call = self.call = ModelCall(content)
        out = call.run(self.deadline - SAFETY_S)  # the one and only model call for this decision
        kind = out["kind"]
        el = time.monotonic() - t0
        if kind in ("auth", "usage_limit"):
            log(f"decision {self.n}: CALLS=1 CLI reports {kind}: {out.get('detail')}")
            if self.player.reply(self, {"decision": self.n, "error": kind}):
                log(f"decision {self.n}: sent down signal {kind}")
            return
        if kind == "cancelled":
            log(f"decision {self.n}: CALLS=1 cancelled after {el:.2f}s")
            return
        if kind in ("timeout", "error"):
            log(f"decision {self.n}: CALLS=1 {kind} after {el:.2f}s: {out.get('detail', '')}; nothing is sent")
            self.player.remember(self, None, None, False, False)
            return
        text = out["text"]
        reply, reason = reply_for(self.n, text, out.get("competing", False))
        sent = time.monotonic() < self.deadline and self.player.reply(self, reply)
        self.player.remember(self, reply.get("frames"), reply.get("say"), sent, reason is None)
        if reason is None:
            log(f"decision {self.n}: CALLS=1 {'sent' if sent else 'dropped'} after {el:.2f}s "
                f"(api {out.get('api_ms')}ms): {summarize_frames(reply['frames'])} | {reply['say']}")
        else:
            log(f"decision {self.n}: CALLS=1 UNUSABLE {'sent unchanged' if sent else 'dropped'} after {el:.2f}s: "
                f"{reason}: {text[:300]!r}")


STOP_SIGNALS = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)


class Waker:
    """Self-pipe: a stop signal only records itself and writes one byte here, which wakes the main loop's select.
    The handler takes no lock, kills nothing and never exits; the main loop then runs the ordinary synchronized
    shutdown (Player.shutdown), which waits for any CLI that is being launched and kills its process group."""

    def __init__(self):
        self.r, self.w = os.pipe()
        os.set_blocking(self.w, False)
        self.signum: int | None = None

    def handler(self, signum, _frame) -> None:
        if self.signum is None:
            self.signum = signum
        try:
            os.write(self.w, b"!")
        except OSError:  # pipe full: a wake byte is already waiting
            pass

    def install(self) -> dict:
        """Install the handler for SIGTERM/SIGHUP/SIGINT; returns the previous handlers."""
        return {s: signal.signal(s, self.handler) for s in STOP_SIGNALS}

    def close(self) -> None:
        for fd in (self.r, self.w):
            try:
                os.close(fd)
            except OSError:
                pass


def handle_line(player: "Player", line: bytes, received: float) -> bool:
    """One message from the referee. Returns False on bye."""
    try:
        msg = json.loads(line)
    except ValueError:
        log(f"unreadable line from referee: {line[:200]!r}")
        return True
    if not isinstance(msg, dict):
        return True
    kind = msg.get("type")
    if kind == "hello":
        player.hello(msg)
    elif kind == "decide":
        player.decide(msg, received)
    elif kind == "game_over":
        log(f"game_over: {json.dumps(msg)}")
    elif kind == "bye":
        log("bye: cancelling outstanding model calls and exiting")
        return False
    else:
        log(f"unknown message type {kind!r}")
    return True


def serve(player: "Player", in_fd: int, waker: Waker) -> int:
    """The main loop: read referee lines from in_fd until bye, end of input or a stop signal, then shut down (every
    model CLI killed, none started after). Returns the exit code."""
    buf = b""
    code = 0
    try:
        while True:
            if waker.signum is not None:
                code = 128 + waker.signum
                log(f"signal {waker.signum}: stopping")
                return code
            ready, _, _ = select.select([in_fd, waker.r], [], [])
            if waker.r in ready:
                try:
                    os.read(waker.r, 512)
                except OSError:
                    pass
                continue  # the signal check at the top of the loop decides
            if in_fd not in ready:
                continue
            chunk = os.read(in_fd, 65536)
            received = time.monotonic()
            if not chunk:
                if buf:
                    handle_line(player, buf, received)
                log("stdin closed; exiting")
                return 0
            buf += chunk
            while b"\n" in buf and waker.signum is None:
                line, buf = buf.split(b"\n", 1)
                if not handle_line(player, line, received):
                    return 0
    finally:
        n = player.shutdown()
        log(f"shutdown: cancelled {n} model call(s); every model CLI process group started was killed")


def main() -> int:
    take_stdout()
    player = Player()
    waker = Waker()
    waker.install()
    return serve(player, sys.stdin.fileno(), waker)


if __name__ == "__main__":
    code = main()
    try:
        _PROTO.flush()
    except (OSError, ValueError):
        pass
    os._exit(code)
