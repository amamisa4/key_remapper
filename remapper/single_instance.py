"""名前付きミューテックスで二重起動（二重フック）を防ぐ。"""

import ctypes

from remapper.winapi import kernel32

MUTEX_NAME = "Local\\KeyRemapper.SingleInstance"
ERROR_ACCESS_DENIED = 5
ERROR_ALREADY_EXISTS = 183


def acquire(name: str = MUTEX_NAME):
    """取得できたらハンドル、起動済みなら None。ハンドルは終了まで保持する。"""
    handle = kernel32.CreateMutexW(None, False, name)
    error = ctypes.get_last_error()
    # 管理者で起動済みのものは、一般権限からだとアクセス拒否になる
    if not handle or error in (ERROR_ALREADY_EXISTS, ERROR_ACCESS_DENIED):
        if handle:
            kernel32.CloseHandle(handle)
        return None
    return handle
