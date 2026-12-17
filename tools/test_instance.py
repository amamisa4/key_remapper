"""
tools/test_instance.py
自動テスト用の key_remapper を、管理者権限なし・ログ有効のテストモードで起動／停止する。

使い方（プロジェクト直下で実行する）:
    .venv\\Scripts\\python.exe tools\\test_instance.py start
    .venv\\Scripts\\python.exe tools\\test_instance.py status
    .venv\\Scripts\\python.exe tools\\test_instance.py stop

安全のため:
  - 通常運用中の key_remapper（別プロセスの main.py）が動いていたら起動しない。
    二重にフックすると、1回のキー入力が2回変換されてしまうため。
  - 停止するのは、このスクリプトが起動した PID だけ。
"""

import os
import subprocess
import sys
import time

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(PROJECT_DIR, "logs")
PID_FILE = os.path.join(LOG_DIR, "test_instance.pid")
STDOUT_LOG = os.path.join(LOG_DIR, "test_instance_stdout.log")
APP_LOG = os.path.join(LOG_DIR, "key_remapper.log")
PYTHON = os.path.join(PROJECT_DIR, ".venv", "Scripts", "python.exe")
READY_TEXT = "起動しました"


def _read_pid():
    try:
        with open(PID_FILE, encoding="ascii") as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def _is_alive(pid) -> bool:
    if not pid:
        return False
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                         capture_output=True, text=True).stdout
    return str(pid) in out


def _other_main_instances():
    """このプロジェクトの main.py を実行中のプロセス（テスト用 PID を除く）を返す。"""
    script = (
        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and "
        "$_.CommandLine -like '*key_remapper*main.py*' -and $_.Name -like 'python*' } | "
        "ForEach-Object { \"$($_.ProcessId)\" }"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                         capture_output=True, text=True).stdout.split()
    own = _read_pid()
    return [int(p) for p in out if p.isdigit() and int(p) != own]


def start() -> int:
    os.makedirs(LOG_DIR, exist_ok=True)
    if _is_alive(_read_pid()):
        print("already running: pid", _read_pid())
        return 0
    others = _other_main_instances()
    if others:
        print(f"ERROR: key_remapper is already running (pid {others}). "
              "Stop the normal instance first, or ask the user to pause it.")
        return 2
    if not os.path.exists(PYTHON):
        print("ERROR: .venv not found. Run `uv sync --locked` first.")
        return 1

    env = dict(os.environ, KEY_REMAPPER_TEST_MODE="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    with open(STDOUT_LOG, "wb") as out:
        proc = subprocess.Popen([PYTHON, os.path.join(PROJECT_DIR, "main.py")],
                                cwd=PROJECT_DIR, env=env, stdout=out, stderr=subprocess.STDOUT)
    with open(PID_FILE, "w", encoding="ascii") as f:
        f.write(str(proc.pid))

    deadline = time.time() + 15
    while time.time() < deadline:
        if proc.poll() is not None:
            print(f"ERROR: exited early (code {proc.returncode}). See {STDOUT_LOG}")
            return 1
        try:
            with open(STDOUT_LOG, encoding="utf-8", errors="replace") as f:
                if READY_TEXT in f.read():
                    print(f"started: pid {proc.pid} (test mode). log: {APP_LOG}")
                    return 0
        except OSError:
            pass
        time.sleep(0.2)
    print(f"ERROR: not ready within 15s. See {STDOUT_LOG}")
    return 1


def stop() -> int:
    pid = _read_pid()
    if not _is_alive(pid):
        print("not running")
    else:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
        print("stopped: pid", pid)
    try:
        os.remove(PID_FILE)
    except OSError:
        pass
    return 0


def status() -> int:
    pid = _read_pid()
    print("running: pid", pid) if _is_alive(pid) else print("not running")
    return 0


def main() -> int:
    cmds = {"start": start, "stop": stop, "status": status}
    if len(sys.argv) != 2 or sys.argv[1] not in cmds:
        print(__doc__)
        return 1
    return cmds[sys.argv[1]]()


if __name__ == "__main__":
    sys.exit(main())
