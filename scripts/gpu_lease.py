"""Cooperative host-local GPU lease. Acquire on the host doing the inference."""
import argparse
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import signal
import subprocess

DEFAULT_LOCK = '/Users/Shared/local-inference.lock'

@contextmanager
def lease(path=DEFAULT_LOCK):
    with Path(path).open('a+') as handle:
        print('Waiting for GPU lease: '+str(path), flush=True)
        fcntl.flock(handle, fcntl.LOCK_EX)
        print('Acquired GPU lease: '+str(path), flush=True)
        # Children inheriting this descriptor retain the lease if the wrapper dies.
        yield handle.fileno()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lock', default=DEFAULT_LOCK)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command[:1] == ['--']:
        command = command[1:]
    if not command:
        parser.error('a command is required after --')
    with lease(args.lock) as fd:
        child = subprocess.Popen(command, pass_fds=(fd,), start_new_session=True)
        previous = {}
        def forward(signum, frame):
            try:
                os.killpg(child.pid, signum)
            except ProcessLookupError:
                pass
        try:
            for signum in (signal.SIGINT, signal.SIGTERM):
                previous[signum] = signal.signal(signum, forward)
            code = child.wait()
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                child.wait()
            for signum, handler in previous.items():
                signal.signal(signum, handler)
    return code if code >= 0 else 128-code

if __name__ == '__main__':
    raise SystemExit(main())
