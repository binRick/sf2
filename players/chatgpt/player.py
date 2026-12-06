"""Referee JSONL endpoint. Only Codex supplies the two gameplay payload fields."""
import asyncio
from collections import deque
from io import BytesIO
import json
import os
from pathlib import Path
import re
import signal
import sys
import time

from PIL import Image

from route import MODEL, ROOT, command, environment


PROMPT = (ROOT / "prompt.txt").read_text()
SCHEMA = ROOT / "reply.schema.json"


def compact(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


class InvalidJSONValue(ValueError):
    pass


def reject_constant(token):
    raise InvalidJSONValue(f"Invalid JSON constant {token}")


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise InvalidJSONValue(f"Duplicate JSON key {key!r}")
        fields[key] = value
    return fields


def strict_json(text):
    return json.loads(text, parse_constant=reject_constant, object_pairs_hook=unique_fields)


def report(message):
    print(message, file=sys.stderr, flush=True)


DOWN_CODES = {
    "usage_limit": "usage_limit", "usage_limit_reached": "usage_limit", "usage_limit_exceeded": "usage_limit",
    "rate_limit_exceeded": "usage_limit", "rate_limit_error": "usage_limit",
    "rate_limited": "usage_limit", "insufficient_quota": "usage_limit", "invalid_token": "auth",
    "refresh_token_expired": "auth", "refresh_token_reused": "auth",
    "invalid_authentication_token": "auth", "not_authenticated": "auth", "authentication_error": "auth",
    "unauthorized": "auth", "model_unavailable": "unavailable", "service_unavailable": "unavailable",
}
HTTP_FAILURES = {"401": "auth", "429": "usage_limit"}
UNRELATED_CODES = {"invalid_request", "invalid_request_error", "unsupported_parameter"}
STATUS_FIELDS = ("code", "status", "status_code", "http_status", "http_status_code")
DOWN_MESSAGES = {
    "usage_limit": (r"(?:you(?:'ve| have) (?:hit|reached) your usage limit|"
                    r"(?:usage limit|rate limit|quota) exceeded|429 too many requests|too many requests)"),
    "auth": (r"(?:401 unauthorized|not logged in|please (?:log in|run codex login)|not authenticated|"
             r"(?:authentication|refresh) token has expired)"),
}


def cli_object(line):
    try:
        value = strict_json(line)
    except InvalidJSONValue:
        return None
    except (ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


NO_CAUSE = object()


def is_failure_record(event):
    kind = event.get("type")
    if kind is None:
        return "error" in event or ("message" in event and any(k in event for k in STATUS_FIELDS))
    return isinstance(kind, str) and (kind in ("turn.failed", "error") or
                                      kind in DOWN_CODES or kind.endswith("_error"))


def structured_causes(fields):
    # Unknown fields add no evidence. None is positive evidence of a different failure.
    for key in ("code", "type"):
        value = fields.get(key)
        if isinstance(value, str):
            if value in DOWN_CODES:
                yield DOWN_CODES[value]
            elif value in UNRELATED_CODES:
                yield None
    for key in STATUS_FIELDS:
        status = fields.get(key)
        if type(status) in (int, str) and re.fullmatch("[45][0-9]{2}", str(status)):
            yield HTTP_FAILURES.get(str(status))


def message_cause(message, *, terminal=False):
    body = re.sub(r"^(?:error:\s*)?(?:(?:unexpected|http) status\s+)?", "",
                  message.strip().casefold())
    for reason, pattern in DOWN_MESSAGES.items():
        if re.match(pattern + r"(?:$|[.:](?:\s|$)|,\s*url:)", body):
            return reason
    if terminal and re.match(r"(?:invalid output schema|invalid schema for response_format 'codex_output_schema')"
                             r"(?:$|[.:](?:\s|$))", body):
        return None
    status = re.match(r"^([45][0-9]{2})\b", body)
    if status and status[1] not in HTTP_FAILURES:
        return None
    return NO_CAUSE


def down_reason(failures, diagnostics):
    # At each level, conflicting causes give no down signal. Only a lack of
    # evidence permits consulting the next level.
    for terminal in (True, False):
        causes = set()
        messages = []
        for failure in failures:
            if (failure.get("type") == "turn.failed") != terminal:
                continue
            fields = failure
            while isinstance(fields, dict):
                causes.update(structured_causes(fields))
                if isinstance(fields.get("message"), str):
                    messages.append(fields["message"])
                fields = fields.get("error")
            if isinstance(fields, str):
                messages.append(fields)
        if not causes:
            causes = {message_cause(message, terminal=terminal) for message in messages} - {NO_CAUSE}
        if causes:
            return causes.pop() if len(causes) == 1 else None
    causes = {message_cause(message) for message in diagnostics} - {NO_CAUSE}
    return causes.pop() if len(causes) == 1 else None


def event_name(value):
    if not isinstance(value, str):
        return ""
    snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    return re.sub(r"[^a-z0-9]+", "_", snake.lower())


TOOL_EVENT = re.compile(
    r"(?:^|_)(?:tool_(?:calls?|use|result|invocation|execution|started|completed)|"
    r"(?:function|mcp|computer|shell|code_interpreter)_call|command_execution|exec_command|"
    r"file_change|patch_apply|file_search|web_search|image_generation|todo_list)(?:_|$)")


def session_violation(event):
    # Inspect typed CLI envelopes and items, never search answer text or tool arguments.
    pending = [(event, False)]
    while pending:
        node, in_session = pending.pop()
        names = (event_name(node.get("type")), event_name(node.get("method")))
        if any(TOOL_EVENT.search(name) for name in names) or node.get("tool_calls") or node.get("toolCalls"):
            return "CLI reported a gameplay tool call"
        if node.get("tools") or node.get("available_tools"):
            return "CLI session advertised tools"
        in_session = in_session or any(name.split("_", 1)[0] in ("session", "thread", "turn") for name in names)
        if in_session and "model" in node and node["model"] != MODEL:
            return "CLI session reported a different model"
        for key in ("session", "thread", "turn", "config", "metadata", "capabilities", "item", "msg", "event",
                    "payload", "params", "content"):
            child = node.get(key)
            children = child if isinstance(child, list) else (child,)
            for value in children:
                if isinstance(value, dict):
                    pending.append((value, in_session or key in ("session", "thread", "turn")))
    return None


async def finish(future):
    # asyncio.wait never forwards the caller's cancellation to its inputs.
    cancelled = None
    while not future.done():
        try:
            await asyncio.wait((future,))
        except asyncio.CancelledError as exc:
            cancelled = exc
    try:
        return future.result()
    finally:
        if cancelled is not None:
            raise cancelled


async def close_cli(launch):
    cli = await launch
    # A launcher can already have exited while its child holds a pipe open.
    try:
        os.killpg(cli.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    await cli.communicate()


async def run_cli(args, prompt):
    launch = asyncio.create_task(asyncio.create_subprocess_exec(
        *args, cwd=ROOT, env=environment(), stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        start_new_session=True))
    try:
        # Even if bye races startup, retain the handle to the new group.
        cli = await asyncio.shield(launch)
        stdout, stderr = await cli.communicate(prompt.encode())
        return cli.returncode, stdout, stderr
    finally:
        await finish(asyncio.create_task(close_cli(launch)))


async def decide(hello, msg, history):
    started = time.monotonic()
    number = msg["decision"]
    # The referee keeps the current shot frozen for the decision. Verify its
    # actual bytes before giving the same path to the CLI.
    try:
        png = Path(msg["screenshot"]).read_bytes()
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("missing PNG signature")
        with Image.open(BytesIO(png), formats=["PNG"]) as image:
            image.verify()
        with Image.open(BytesIO(png), formats=["PNG"]) as image:
            image.load()
    except Exception as exc:
        report(f"decision={number} screenshot failed: {exc}")
        return
    observation = {k: v for k, v in msg.items() if k != "screenshot"}
    prompt = PROMPT + "\n" + compact({"hello": hello, "recent": list(history), "current": observation})
    args = command() + ["--strict-config", "--image", msg["screenshot"],
                        "--output-schema", str(SCHEMA), "-"]
    try:
        returncode, stdout, stderr = await run_cli(args, prompt)
    except OSError as exc:
        report(str(exc))
        return  # Referee clocks a late answer for a local launcher fault.

    raw = None
    failures = []
    diagnostics = []
    completed = False
    for line in stdout.splitlines():
        event = cli_object(line)
        if event is None:
            report("Ambiguous CLI event")
            return
        kind = event.get("type")
        violation = session_violation(event)
        if violation:
            report(violation)
            return
        if kind == "turn.completed":
            completed = True
        if is_failure_record(event):
            failures.append(event)
        item = event.get("item")
        if (raw is None and kind == "item.completed" and isinstance(item, dict)
                and item.get("type") == "agent_message"
                and item.get("phase", event.get("phase")) != "commentary"):
            # An empty or malformed first answer still consumes the decision.
            raw = item.get("text")
            if not isinstance(raw, str):
                raw = ""
    elapsed = time.monotonic() - started
    report(f"decision={number} model_seconds={elapsed:.3f} exit={returncode}")
    ambiguous_diagnostic = False
    for line in stderr.splitlines():
        event = cli_object(line)
        if event is None:
            ambiguous_diagnostic = True
            continue
        violation = session_violation(event)
        if violation:
            report(violation)
            return
        if is_failure_record(event):
            failures.append(event)
        elif not event:
            diagnostics.append(line.decode(errors="replace"))

    # A failed turn is authoritative. Otherwise a first answer with a completed
    # turn (or, for streams without a terminal event, a clean exit) is final.
    failed = any(event.get("type") == "turn.failed" for event in failures)
    have_answer = raw is not None and (completed or returncode == 0)
    if failed or not have_answer:
        if ambiguous_diagnostic:
            report("Ambiguous CLI diagnostic")
            return
        reason = down_reason(failures, diagnostics)
        if reason:
            print(compact({"decision": number, "error": reason}), flush=True)
        return
    try:
        payload = strict_json(raw)
        if (isinstance(payload, dict) and "error" not in payload
                and ("decision" not in payload or
                     (type(payload["decision"]) is int and payload["decision"] == number))):
            reply = {**payload, "decision": number}
        else:
            reply = {"decision": number, "raw": payload}
        line = compact(reply)
    except (ValueError, RecursionError):
        # Preserve the original text when decoding or strict encoding fails.
        reply = {"decision": number, "raw": raw}
        line = compact(reply)
    print(line, flush=True)
    history.append({"observation": observation, "reply": reply})


async def stop_task(task):
    if task is None:
        return
    task.cancel()
    # Collect the child's cancellation as a result. A cancellation of this
    # parent propagates separately, once the child has finished shutting down.
    result, = await finish(asyncio.gather(task, return_exceptions=True))
    if isinstance(result, Exception):
        report(f"decision failed: {result}")


async def main():
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    transport, _ = await loop.connect_read_pipe(lambda: protocol, sys.stdin.buffer)
    main_task = asyncio.current_task()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, main_task.cancel)
    hello = {}
    active = None
    history = deque(maxlen=2)
    try:
        while line := await reader.readline():
            try:
                msg = strict_json(line)
            except (ValueError, RecursionError) as exc:
                report(f"Invalid referee JSON: {exc}")
                continue
            if msg["type"] == "bye":
                break
            previous, active = active, None
            await stop_task(previous)
            if msg["type"] == "hello":
                hello = msg
                history.clear()
            elif msg["type"] == "decide":
                active = asyncio.create_task(decide(hello, msg, history))
    finally:
        try:
            await stop_task(active)
        finally:
            transport.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except asyncio.CancelledError:
        pass
