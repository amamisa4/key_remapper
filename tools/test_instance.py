"""テストモードの key_remapper を起動・停止する。

    .venv\\Scripts\\python.exe tools\\test_instance.py start|status|stop

通常運用の key_remapper が動いていれば、main.py 自身が二重起動を拒否する。
停止するのは、このスクリプトが起動した PID だけ。
"""

import os
import subprocess
import sys
import time

if __package__ in (None, ""):
    import _path  # noqa: F401
else:
    from tools import _path  # noqa: F401

from remapper.app import EXIT_ALREADY_RUNNING
from remapper.logger import LOG_FILE
from remapper.test_mode import ENV_NAME
from tools._path import PROJECT_DIR

LOG_DIR = os.path.dirname(LOG_FILE)
PID_FILE = os.path.join(LOG_DIR, "test_instance.pid")
STDOUT_LOG = os.path.join(LOG_DIR, "test_instance_stdout.log")
PYTHON = os.path.join(PROJECT_DIR, ".venv", "Scripts", "python.exe")
READY_TEXT = "起動しました。"
TIMEOUT_SECONDS = 15


def _read_pid() -> int | None:
    try:
        with open(PID_FILE, encoding="ascii") as file:
            return int(file.read().strip())
    except (OSError, ValueError):
        return None


def _is_alive(pid: int | None) -> bool:
    if not pid:
        return False
    result = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FI", "IMAGENAME eq python.exe",
                             "/NH"], capture_output=True, text=True, errors="replace", check=False)
    return str(pid) in result.stdout.split()


def _spawn() -> subprocess.Popen:
    env = dict(os.environ, **{ENV_NAME: "1"}, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    with open(STDOUT_LOG, "wb") as output:
        return subprocess.Popen([PYTHON, os.path.join(PROJECT_DIR, "main.py")], cwd=PROJECT_DIR,
                                env=env, stdout=output, stderr=subprocess.STDOUT)


def _output_has(text: str) -> bool:
    with open(STDOUT_LOG, encoding="utf-8", errors="replace") as file:
        return text in file.read()


def _wait_until_ready(process) -> int:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            if process.returncode == EXIT_ALREADY_RUNNING:
                print("ERROR: key_remapper is already running. Ask the user to exit it first.")
            else:
                print(f"ERROR: exited early (code {process.returncode}). See {STDOUT_LOG}")
            return process.returncode or 1
        if _output_has(READY_TEXT):
            print(f"started: pid {process.pid} (test mode). log: {LOG_FILE}")
            return 0
        time.sleep(0.2)
    print(f"ERROR: not ready within {TIMEOUT_SECONDS}s. See {STDOUT_LOG}")
    return 1


def start() -> int:
    if _is_alive(_read_pid()):
        print("already running: pid", _read_pid())
        return 0
    os.makedirs(LOG_DIR, exist_ok=True)
    process = _spawn()
    with open(PID_FILE, "w", encoding="ascii") as file:
        file.write(str(process.pid))
    return _wait_until_ready(process)


def stop() -> int:
    pid = _read_pid()
    if _is_alive(pid):
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
        print("stopped: pid", pid)
    else:
        print("not running")
    if os.path.exists(PID_FILE):
        os.remove(PID_FILE)
    return 0


def status() -> int:
    pid = _read_pid()
    print(f"running: pid {pid}" if _is_alive(pid) else "not running")
    return 0


def main(argv: list[str]) -> int:
    commands = {"start": start, "stop": stop, "status": status}
    if len(argv) != 1 or argv[0] not in commands:
        print(__doc__)
        return 1
    return commands[argv[0]]()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
