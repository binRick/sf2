"""Local JSONL and cancellation tests. No subscription access or practice games."""
import asyncio
import contextlib
import io
import itertools
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch

from PIL import Image

import player
from route import ROOT, environment


# Only this fixture's PATH contains the fake codex executable.
STUB = """
import json, os, subprocess, sys, time
from pathlib import Path
root = Path(__file__).parent
args = sys.argv[1:]
assert args[-1] == "-" and "--image" in args
assert args[args.index("-m") + 1] == "gpt-6.2-astra"
assert 'forced_login_method="chatgpt"' in args and 'model_reasoning_effort="low"' in args
assert 'model_provider="openai"' in args and 'web_search="disabled"' in args
assert 'mcp_servers={}' in args and 'tools.update_plan.enabled=false' in args
disabled = {args[i+1] for i, arg in enumerate(args) if arg == "--disable"}
assert {"shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent",
        "view_image", "tool_search", "browser_use", "computer_use", "code_mode"} <= disabled
assert "--strict-config" in args and "--ignore-user-config" in args
assert "current" not in " ".join(args)
png = Path(args[args.index("--image")+1])
assert png.read_bytes() == (root / "observation.png").read_bytes()
instructions, observation = sys.stdin.read().rsplit("\\n", 1)
assert instructions == Path("prompt.txt").read_text()
request = json.loads(observation)
current = request["current"]
assert request["hello"]["side"] == current["side"]
assert request["hello"]["character"] == current["character"]
assert current["facts"]["timer"] == 87
n = current["decision"]
if (root / "transcript").exists():
    fixture = json.loads((root / "transcript").read_text())
    for stream, lines in ((sys.stdout, fixture["stdout"]), (sys.stderr, fixture["stderr"])):
        for line in lines:
            print(line if isinstance(line, str) else json.dumps(line), file=stream)
    sys.exit(fixture["status"])
if n in [3, 4]:
    print(json.dumps({"type": "error", "message": {3: "Usage limit exceeded", 4: "401 Unauthorized"}[n]}))
    sys.exit(1)
if n == 5:
    print(json.dumps({"type": "error", "message": "Unclassified CLI error"}))
    sys.exit(1)
if n in (7, 8):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
    marker = root / "starting"
    marker.write_text(json.dumps([os.getpid(), os.getpgrp(), child.pid]))
    marker.rename(root / "ready")
    if n == 7:
        child.wait()
    sys.exit(0)
frames = [["right", "MP"], [], ["left","down"]] * 4
if n == 2:
    frames = [["right", "left", "unrecognized"]]
text = json.dumps({"frames": frames, "say": "I step in."})
if (root / "answer").exists():
    text = (root / "answer").read_text()
print(json.dumps({"type":"thread.started","thread_id":"test"}))
print(json.dumps({"type":"item.completed","item":{"type":"agent_message","text":text}}))
print(json.dumps({"type":"turn.completed"}))
"""


class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        stub = self.root / "codex"
        stub.write_text(f"#!{sys.executable} -B\n" + STUB)
        stub.chmod(0o755)
        self.png = self.root / "observation.png"
        Image.new("RGB", (2, 2), "blue").save(self.png)
        env = {**environment(), "PATH": str(self.root) + os.pathsep + os.environ["PATH"]}
        self.proc = subprocess.Popen([str(ROOT / "run")], cwd=ROOT, env=env,
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.cleanup_process)
        self.sel = selectors.DefaultSelector()
        self.addCleanup(self.sel.close)
        self.sel.register(self.proc.stdout, selectors.EVENT_READ)

    def cleanup_process(self):
        if self.proc.poll() is None:
            self.send({"type":"bye"})
        try:
            self.proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.communicate()
            raise

    def send(self, msg):
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()

    def hello(self, side, character):
        self.seat = {"side":side, "character":character}
        self.send({"type":"hello", **self.seat})

    def ask(self, number):
        self.send({"type":"decide", **self.seat, "decision":number,
                   "screenshot":str(self.png), "facts":{"timer":87}})

    def receive(self):
        self.assertTrue(self.sel.select(2))
        return json.loads(self.proc.stdout.readline())

    def test_buttons_and_lifecycle(self):
        self.hello("P2", "ken")
        self.ask(1)
        self.assertEqual(self.receive(), {"decision":1, "frames":[["right","MP"],[],["left","down"]] * 4,
                                          "say":"I step in."})
        self.ask(2)
        self.assertEqual(self.receive()["frames"], [["right","left","unrecognized"]])
        self.send({"type":"game_over", "winner":"P2"})
        self.send({"type":"bye"})
        self.assertEqual(self.proc.wait(timeout=2), 0)
        self.assertEqual(self.proc.stdout.read(), "")

    def test_failures(self):
        self.hello("P1", "ryu")
        for n, reason in [(3, "usage_limit"), (4, "auth")]:
            self.ask(n)
            self.assertEqual(self.receive(), {"decision":n, "error":reason})
        self.ask(5)
        self.assertFalse(self.sel.select(0.3))

    def transcript(self, stdout, stderr=(), status=0):
        (self.root / "transcript").write_text(json.dumps({
            "stdout": stdout, "stderr": stderr, "status": status}))

    def test_first_answer_survives_later_valid_plan(self):
        self.hello("P1", "ryu")
        short = {"frames": [["HP"]] * 11, "say": "First."}
        later = {"frames": [["LP"]] * 12, "say": "Second."}
        for n, (first, metadata, expected) in enumerate([
                (json.dumps(short), {}, short),
                ("bad JSON", {"phase": "final_answer"}, {"raw": "bad JSON"}),
                ("", {}, {"raw": ""})], start=11):
            with self.subTest(n=n):
                events = [{"type": "item.completed", "item": {"type": "agent_message",
                           "text": text, **phase}} for text, phase in [
                    ("Thinking.", {"phase": "commentary"}), (first, metadata),
                    (json.dumps(later), {"phase": "final_answer"})]]
                self.transcript(events)
                self.ask(n)
                self.assertEqual(self.receive(), {"decision": n, **expected})

    def test_completed_first_answer_survives_launcher_failure(self):
        self.hello("P2", "ken")
        short = {"frames": [["HP"]] * 11, "say": "Hold."}
        later = {"frames": [["LP"]] * 12, "say": "Advance."}
        events = [{"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(plan)}}
                  for plan in (short, later)]
        self.transcript([{"type": "session.started", "model": player.MODEL, "tools": []},
                         *events, {"type": "turn.completed"}], ["401 Unauthorized"], 1)
        self.ask(11)
        self.assertEqual(self.receive(), {"decision": 11, **short})
        self.send({"type": "bye"})
        self.assertEqual(self.proc.wait(timeout=2), 0)
        self.assertEqual(self.proc.stdout.read(), "")

    def test_noisy_streams_and_failure_precedence(self):
        self.hello("P2", "ken")
        noise = ["codex diagnostic", [], None, {"type": "item.completed", "item": None}]
        for n, (events, stderr, expected) in enumerate([
                ([], ["ERROR: unexpected status 401 Unauthorized: session expired"], "auth"),
                ([], [{"error": {"code": "rate_limit_exceeded"}}], "usage_limit"),
                ([{"type": "turn.failed", "error": {"status_code": 401}}], [], "auth"),
                ([{"type": "turn.failed", "error": {"type": "authentication_error", "code": "invalid_token",
                   "status_code": 401, "message": "401Unauthorized"}}], [], "auth"),
                ([{"type": "turn.failed", "error": {"type": "rate_limit_error", "status_code": 429}}],
                 [], "usage_limit"),
                ([{"type": "turn.failed", "error": {"code": "refresh_token_expired",
                   "message": "Usage limit exceeded"}}], ["429 Too Many Requests"], "auth")
                ], start=11):
            with self.subTest(n=n):
                self.transcript(noise + events, stderr, 1)
                self.ask(n)
                self.assertEqual(self.receive(), {"decision": n, "error": expected})

    def test_session_model_and_noisy_valid_answer(self):
        self.hello("P1", "ryu")
        plan = {"frames": [["LK", "down"], ["LP"], [], ["right"]] * 3, "say": "Advance."}
        answer = {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(plan)}}
        for n, model in [(11, "unexpected-model"), (12, "gpt-6.2-astra")]:
            self.transcript([{"type": "session.started", "session": {"model": model}},
                             "diagnostic before answer", answer, "diagnostic after answer"])
            self.ask(n)
            if n == 11:
                self.assertFalse(self.sel.select(0.3))
            else:
                self.assertEqual(self.receive(), {"decision": n, **plan})

    def test_incidental_diagnostics_only_fail_one_decision(self):
        self.hello("P1", "ryu")
        for n, message in enumerate([
                "failed to parse usage limit configuration", "invalid key: usage_limit",
                "failed to connect to local settings database",
                "error parsing '401 Unauthorized' example",
                "failed to initialize in-process app-server client"], start=11):
            with self.subTest(message=message):
                self.transcript([{"type": "turn.failed", "error": {"message": message}}],
                                [message, {"type": "warning", "code": "unauthorized",
                                           "message": "Diagnostic counter"}], 1)
                self.ask(n)
                self.assertFalse(self.sel.select(0.3))
        (self.root / "transcript").unlink()
        self.ask(16)
        self.assertEqual(self.receive()["decision"], 16)

    def test_nonstandard_constants_send_one_broken_reply_each(self):
        self.hello("P1", "ryu")
        answer = self.root / "answer"
        for number, token in enumerate(("NaN", "Infinity", "-Infinity"), start=11):
            with self.subTest(token=token):
                raw = '  {\n"frames": [["LP"], [' + token + ']], "say": "Keep this."}\n'
                answer.write_text(raw)
                self.ask(number)
                self.assertEqual(self.receive(), {"decision": number, "raw": raw})
        # Quoted tokens are ordinary text. The next decision must still work.
        valid = {"frames": [[], ["down", "HP"], ["LP"]] * 4, "say": "Infinity"}
        answer.write_text(json.dumps(valid))
        self.ask(14)
        self.assertEqual(self.receive(), {"decision": 14, **valid})
        self.send({"type": "bye"})
        self.assertEqual(self.proc.wait(timeout=2), 0)
        self.assertEqual(self.proc.stdout.read(), "")

    def test_invalid_constant_in_model_decision_cannot_be_hidden(self):
        self.hello("P2", "ken")
        raw = '{"decision":NaN,"say":"Hold.","frames":' + json.dumps([[]] * 12) + '}'
        (self.root / "answer").write_text(raw)
        self.ask(11)
        self.assertEqual(self.receive(), {"decision": 11, "raw": raw})

    def test_duplicate_keys_and_concatenated_answers_preserve_raw(self):
        self.hello("P1", "ryu")
        first = json.dumps([["HP"]] * 11)
        second = json.dumps([["LP"]] * 12)
        plan = '{"frames":' + second + ',"say":"Later."}'
        for n, raw in enumerate((
                ' \n{"frames":' + first + ',"frames":' + second + ',"say":"Hold."}\n',
                r'{"say":"A","s\u0061y":"A","frames":' + second + '}',
                '{"extra":[{"x":1,"x":2}],"say":"Hold.","frames":' + second + '}',
                '{"decision":10,"decision":11,"say":"Hold.","frames":' + second + '}',
                plan + '\n' + plan), start=11):
            with self.subTest(n=n):
                self.transcript([{"type": "item.completed", "item": {
                    "type": "agent_message", "text": text}} for text in (raw, plan)])
                self.ask(n)
                self.assertEqual(self.receive(), {"decision": n, "raw": raw})

    def test_ambiguous_cli_metadata_cannot_select_a_plan(self):
        self.hello("P2", "ken")
        self.transcript(['{"type":"session.started","model":"wrong","model":"gpt-6.2-astra"}',
                         {"type": "item.completed", "item": {"type": "agent_message",
                          "text": json.dumps({"frames": [[]] * 12, "say": "Hold."})}}])
        self.ask(11)
        self.assertTrue(self.stderr_ready())
        self.send({"type": "bye"})
        self.assertEqual(self.proc.wait(timeout=2), 0)
        self.assertEqual(self.proc.stdout.read(), "")

    def test_model_cannot_replace_decision_or_signal_down(self):
        self.hello("P1", "ryu")
        for n, field in enumerate(({"decision": 4}, {"decision": True}, {"error": "auth"}), start=11):
            with self.subTest(field=field):
                payload = {"frames": [["LP"]] * 12, "say": "Hold.", **field}
                (self.root / "answer").write_text(json.dumps(payload))
                self.ask(n)
                self.assertEqual(self.receive(), {"decision": n, "raw": payload})

    def stderr_ready(self):
        with selectors.DefaultSelector() as selector:
            selector.register(self.proc.stderr, selectors.EVENT_READ)
            return selector.select(2)

    def test_terminal_schema_rejection_overrides_weaker_401(self):
        self.hello("P1", "ryu")
        terminal = {"type": "turn.failed", "error": {"message": "Invalid output schema"}}
        earlier = {"type": "error", "message": "401 Unauthorized"}
        for n, (stdout, stderr) in enumerate([([terminal], ["401 Unauthorized"]),
                                               ([earlier, terminal], [])], start=11):
            with self.subTest(stdout=stdout, stderr=stderr):
                self.transcript(stdout, stderr, 1)
                self.ask(n)
                self.assertTrue(self.stderr_ready())
                self.assertIn(f"decision={n} ", self.proc.stderr.readline())
                (self.root / "transcript").unlink()
                self.ask(n + 20)
                # The first reply must belong to the next, successful decision.
                self.assertEqual(self.receive(), {"decision": n + 20, "say": "I step in.",
                                                  "frames": [["right", "MP"], [], ["left", "down"]] * 4})
                self.assertIn(f"decision={n + 20} ", self.proc.stderr.readline())

    def test_structured_non_down_failure_overrides_conflicting_diagnostics(self):
        self.hello("P2", "ken")
        auxiliary = {"type": "error", "error": {"status_code": 401}}
        for n, (cause, stderr) in enumerate([
                ({"type": "invalid_request_error", "status_code": 400, "message": "Invalid output schema"},
                 ["401 Unauthorized"]),
                ({"http_status_code": "404", "message": "Quota exceeded"}, [auxiliary]),
                ({"code": "unsupported_parameter"}, ["429 Too Many Requests"]),
                ({"type": "invalid_request_error"}, ["Not logged in"]),
                ({"error": {"http_status": 422}}, ["429 Too Many Requests"]),
                ({"message": "unexpected status 400 Bad Request: Invalid output schema"},
                 ["401 Unauthorized"])], start=11):
            with self.subTest(cause=cause):
                self.transcript([auxiliary, {"type": "turn.failed", "error": cause}], stderr, 1)
                self.ask(n)
                self.assertTrue(self.stderr_ready())
                self.assertIn(f"decision={n} ", self.proc.stderr.readline())
                # A subsequent working decision is an ordering barrier for stdout.
                self.transcript([{"type": "error", "error": {"code": "model_unavailable"}}], [], 1)
                self.ask(n + 20)
                self.assertEqual(self.receive(), {"decision": n + 20, "error": "unavailable"})
                self.assertIn(f"decision={n + 20} ", self.proc.stderr.readline())

    def check_launcher_child(self, number, terminate=False):
        self.hello("P1", "ken")
        self.ask(number)
        deadline = time.monotonic() + 2
        marker = self.root / "ready"
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        launcher, group, child = json.loads(marker.read_text())
        self.assertEqual(group, launcher)
        self.assertEqual(os.getpgid(child), group)
        if number == 8:
            self.assert_process_exited(launcher)
        if terminate:
            self.proc.send_signal(signal.SIGTERM)
        else:
            self.send({"type":"bye"})
        self.assertEqual(self.proc.wait(timeout=2), 0)
        self.assertEqual(self.proc.stdout.read(), "")
        self.assert_process_exited(launcher)
        self.assert_process_exited(child)

    def assert_process_exited(self, pid):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.01)
        self.fail(f"Fixture process {pid} still exists")

    def test_bye_cancels_launcher_and_child(self):
        self.check_launcher_child(7)

    def test_bye_cancels_child_after_launcher_exits(self):
        self.check_launcher_child(8)

    def test_sigterm_cleans_up_active_group(self):
        self.check_launcher_child(7, terminate=True)


class DecisionTest(unittest.IsolatedAsyncioTestCase):
    async def decision_output(self, events, stderr=(), exit_code=0):
        def stream(lines):
            return b"".join((line if isinstance(line, str) else json.dumps(line)).encode() + b"\n"
                            for line in lines)

        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            png = Path(temp) / "current.png"
            Image.new("RGB", (2, 2)).save(png)
            out = io.StringIO()
            with (patch.object(player, "run_cli", new_callable=AsyncMock,
                               return_value=(exit_code, stream(events), stream(stderr))),
                  contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO())):
                await player.decide({}, {"decision": 1, "screenshot": str(png)}, [])
            return [json.loads(line) for line in out.getvalue().splitlines()]

    async def test_first_answer_terminal_exit_diagnostic_matrix(self):
        later = {"type": "item.completed", "item": {"type": "agent_message", "text": "{}"}}
        terminals = {
            "completed": [{"type": "turn.completed"}],
            "failed": [{"type": "turn.failed", "error": {"type": "rate_limit_error"}}],
            "absent": [],
        }
        for count, terminal, exit_code, diagnostic in itertools.product(
                (12, 11), terminals, (0, 1), ("launcher diagnostic", "401 Unauthorized")):
            with self.subTest(count=count, terminal=terminal, exit_code=exit_code, diagnostic=diagnostic):
                plan = {"frames": [["HP"]] * count, "say": "Hold."}
                first = {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(plan)}}
                events = [{"type": "session.started", "model": player.MODEL}, first, later, *terminals[terminal]]
                if terminal == "failed":
                    expected = [{"decision": 1, "error": "usage_limit"}]
                elif terminal == "completed" or exit_code == 0:
                    expected = [{"decision": 1, **plan}]
                elif diagnostic == "401 Unauthorized":
                    expected = [{"decision": 1, "error": "auth"}]
                else:
                    expected = []
                self.assertEqual(await self.decision_output(events, [diagnostic], exit_code), expected)

    async def test_authoritative_failed_turn_with_completion(self):
        answer = {"type": "item.completed", "item": {"type": "agent_message", "text": "broken"}}
        completed = {"type": "turn.completed"}
        failed = {"type": "turn.failed", "error": {"status_code": 400}}
        for stdout, stderr in (([completed, failed], []), ([failed, completed], []), ([completed], [failed])):
            with self.subTest(stdout=stdout, stderr=stderr):
                self.assertEqual(await self.decision_output([answer, *stdout], [*stderr, "401 Unauthorized"]), [])
        # A structured diagnostic is still auxiliary unless it actually reports a failed turn.
        self.assertEqual(await self.decision_output([answer, completed], [{"type": "error", "code": 401}], 1),
                         [{"decision": 1, "raw": "broken"}])

    async def test_session_tools_and_gameplay_tool_events(self):
        plan = {"frames": [["HP"]] * 12, "say": "Hold."}
        answer = {"type": "item.completed", "item": {"type": "agent_message", "text": json.dumps(plan)}}
        completed = {"type": "turn.completed"}
        for bad in (
                {"type": "session.started", "tools": ["shell"]},
                {"type": "session.configured", "session": {"tools": [{"name": "shell"}]}},
                {"type": "session.updated", "session": {"config": {"tools": {"shell": {}}}}},
                {"type": "event_msg", "msg": {"type": "session_configured", "tools": ["shell"]}},
                {"type": "turn.started", "turn": {"model": "other"}},
                {"type": "tool_call"}, {"type": "response.function_call_arguments.delta"},
                {"type": "response.output_item.added", "item": {"type": "computer_call"}},
                {"type": "item.started", "item": {"type": "command_execution"}},
                {"type": "item.completed", "item": {"type": "mcp_tool_call"}},
                {"method": "item/started", "params": {"item": {"type": "webSearch"}}}):
            with self.subTest(bad=bad):
                self.assertEqual(await self.decision_output([bad, answer, completed]), [])
                self.assertEqual(await self.decision_output([answer, completed, bad], ["401 Unauthorized"], 1), [])
                self.assertEqual(await self.decision_output([answer, completed], [bad]), [])
        for metadata in ({}, {"tools": []}):
            with self.subTest(metadata=metadata):
                self.assertEqual(await self.decision_output([{"type": "session.started", **metadata},
                                                             answer, completed]), [{"decision": 1, **plan}])

    async def test_current_image_is_read_before_each_launch(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as temp:
            png = Path(temp) / "current.png"
            msg = {"decision": 1, "screenshot": str(png)}
            with patch.object(player, "run_cli", new_callable=AsyncMock,
                              return_value=(1, b"", b"")) as cli, contextlib.redirect_stderr(io.StringIO()):
                Image.new("RGB", (2, 2)).save(png)
                valid = png.read_bytes()
                await player.decide({}, msg, [])
                cli.assert_awaited_once()
                args, _ = cli.await_args.args
                self.assertEqual(args[args.index("--image") + 1], str(png))
                with patch.object(Path, "read_bytes", side_effect=PermissionError):
                    await player.decide({}, msg, [])
                    cli.assert_awaited_once()
                png.unlink()
                for content in (None, b"", b"not an image", valid[:8], valid[:32]):
                    with self.subTest(content=content):
                        if content is not None:
                            png.write_bytes(content)
                        await player.decide({}, {**msg, "decision": 2}, [])
                        self.assertEqual(cli.await_count, 1)
                png.write_bytes(valid)
                await player.decide({}, {**msg, "decision": 3}, [])
                self.assertEqual(cli.await_count, 2)

    async def test_repeated_signals_during_ordinary_stop_preserve_pending_launch(self):
        loop = asyncio.get_running_loop()
        handlers = {}
        launching = asyncio.Event()
        closing = asyncio.Event()
        draining = asyncio.Event()
        release_launch = asyncio.Event()
        release_drain = asyncio.Event()
        transport = Mock()
        cli = Mock(pid=43)
        original_close = player.close_cli

        async def launch(*args, **kwargs):
            launching.set()
            await release_launch.wait()
            return cli

        async def drain():
            draining.set()
            await release_drain.wait()

        async def close(task):
            closing.set()
            await original_close(task)

        async def decide(*args):
            nonlocal child
            child = asyncio.current_task()
            await player.run_cli(["fixture"], "")

        async def connect(factory, pipe):
            nonlocal protocol
            protocol = factory()
            protocol.data_received(b'{"type":"decide"}\n')
            return transport, protocol

        cli.communicate = AsyncMock(side_effect=drain)
        protocol = child = None
        with (patch.object(loop, "connect_read_pipe", connect),
              patch.object(loop, "add_signal_handler", handlers.__setitem__),
              patch.object(player, "decide", decide),
              patch.object(asyncio, "create_subprocess_exec", launch),
              patch.object(player, "close_cli", close),
              patch.object(os, "killpg") as kill):
            parent = asyncio.create_task(player.main())
            try:
                async with asyncio.timeout(2):
                    await launching.wait()
                    protocol.data_received(b'{"type":"game_over"}\n')
                    await closing.wait()
                    for sig in (signal.SIGTERM, signal.SIGTERM, signal.SIGINT):
                        handlers[sig]()
                        child.cancel()
                        await asyncio.sleep(0)
                        self.assertFalse(parent.done())
                        self.assertFalse(child.done())
                        kill.assert_not_called()
                    release_launch.set()
                    await draining.wait()
                    kill.assert_called_once_with(cli.pid, signal.SIGKILL)
                    handlers[signal.SIGTERM]()
                    child.cancel()
                    await asyncio.sleep(0)
                    self.assertFalse(parent.done())
                    transport.close.assert_not_called()
                    release_drain.set()
                    with self.assertRaises(asyncio.CancelledError):
                        await parent
                    self.assertTrue(child.cancelled())
                    cli.communicate.assert_awaited_once_with()
                    transport.close.assert_called_once_with()
            finally:
                release_launch.set()
                release_drain.set()
                parent.cancel()
                await asyncio.gather(parent, return_exceptions=True)


class FailureCauseTest(unittest.TestCase):
    def test_terminal_schema_message_forms_and_auth_rate_boundaries(self):
        for message, expected in (
                ("ERROR: INVALID OUTPUT SCHEMA.", None),
                ("Invalid output schema: missing required property", None),
                ("Invalid schema for response_format 'codex_output_schema': In context=()", None),
                ("401 Unauthorized: Invalid output schema", "auth"),
                ("429 Too Many Requests: Invalid output schema", "usage_limit"),
                ("retrying after 'Invalid output schema'", "auth"),
                ("Invalid output schema cache credentials", "auth")):
            with self.subTest(message=message):
                terminal = {"type": "turn.failed", "error": {"message": message}}
                self.assertEqual(player.down_reason([terminal], ["401 Unauthorized"]), expected)

    def test_structured_field_permutations_and_conflicts(self):
        for fields, expected in (
                ({"code": "unfamiliar", "type": "authentication_error", "status_code": 401}, "auth"),
                ({"code": "unfamiliar", "type": "new_type", "status_code": "429"}, "usage_limit"),
                ({"code": "invalid_token", "type": "new_type"}, "auth"),
                ({"code": "unfamiliar", "type": "rate_limit_error"}, "usage_limit"),
                ({"type": "new_error", "code": "unknown", "message": "429 Too Many Requests"}, "usage_limit"),
                ({"code": "invalid_request", "type": "unknown", "status_code": 400}, None),
                ({"code": "invalid_token", "type": "rate_limit_error"}, None),
                ({"code": "invalid_token", "status_code": 400}, None),
                ({"status": "429", "http_status": 401}, None)):
            for pairs in itertools.permutations(fields.items()):
                with self.subTest(pairs=pairs):
                    terminal = {"type": "turn.failed", "error": dict(pairs)}
                    diagnostic = "429 Too Many Requests" if expected == "auth" else "401 Unauthorized"
                    self.assertEqual(player.down_reason([terminal], [diagnostic]), expected)

    def test_missing_and_unknown_terminal_fields_allow_fallback(self):
        for fields in ({}, {"code": "unfamiliar", "type": "new_type"}, {"status_code": None}):
            terminal = {"type": "turn.failed", "error": fields}
            with self.subTest(fields=fields):
                self.assertIsNone(player.down_reason([terminal], ["launcher diagnostic"]))
                self.assertEqual(player.down_reason([terminal], ["401 Unauthorized"]), "auth")


if __name__ == "__main__":
    unittest.main()
