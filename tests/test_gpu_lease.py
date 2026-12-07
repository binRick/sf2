import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/gpu_lease.py'

def test_serializes_and_releases_on_command_failure(tmp_path):
    lock = tmp_path / 'gpu.lock'
    ready = tmp_path / 'ready'
    release = tmp_path / 'release'
    acquired = tmp_path / 'second'
    first_code = ('import pathlib,time,sys; '
                  f'p=pathlib.Path({str(ready)!r}); p.touch(); '
                  f'q=pathlib.Path({str(release)!r}); '
                  '\nwhile not q.exists(): time.sleep(.01)\nsys.exit(7)')
    first = subprocess.Popen([sys.executable, str(SCRIPT), '--lock', str(lock), '--', sys.executable, '-c', first_code])
    import time
    deadline = time.monotonic()+10
    while not ready.exists() and time.monotonic()<deadline:
        time.sleep(.01)
    assert ready.exists()
    second = subprocess.Popen([sys.executable, str(SCRIPT), '--lock', str(lock), '--', sys.executable, '-c', f'import pathlib; pathlib.Path({str(acquired)!r}).touch()'])
    try:
        time.sleep(.15)
        assert not acquired.exists()
    finally:
        release.touch()
        assert first.wait(timeout=10)==7
        assert second.wait(timeout=10)==0
    assert acquired.exists()
