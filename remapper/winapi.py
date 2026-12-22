"""複数のモジュールで共有する Win32 の定義。

pystray や pywin32 と引数の型指定が衝突しないよう、専用の WinDLL を使う。
"""

import ctypes
import ctypes.wintypes as wt

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)

WH_KEYBOARD_LL, WH_MOUSE_LL = 13, 14
WM_DESTROY, WM_ACTIVATE, WM_SETFOCUS, WM_KILLFOCUS = 0x0002, 0x0006, 0x0007, 0x0008
WM_PAINT, WM_QUIT, WM_ERASEBKGND = 0x000F, 0x0012, 0x0014
WM_KEYDOWN, WM_KEYUP, WM_CHAR = 0x0100, 0x0101, 0x0102
WM_SYSKEYDOWN, WM_SYSKEYUP, WM_TIMER = 0x0104, 0x0105, 0x0113
WM_APP = 0x8000
WS_POPUP = 0x80000000
WS_EX_TOPMOST, WS_EX_TOOLWINDOW = 0x00000008, 0x00000080
CS_DROPSHADOW = 0x00020000
MONITOR_DEFAULTTONEAREST = 2
IDC_ARROW = 32512


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HANDLE),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wt.HDC), ("fErase", wt.BOOL), ("rcPaint", wt.RECT),
                ("fRestore", wt.BOOL), ("fIncUpdate", wt.BOOL),
                ("rgbReserved", ctypes.c_byte * 32)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                ("dwFlags", wt.DWORD)]


def _declare(function, restype, *argtypes):
    function.restype = restype
    function.argtypes = argtypes


# 64bit で切り詰められる値（ハンドル、ポインタ、LPARAM）を扱う関数は型を指定する
_declare(user32.DefWindowProcW, LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_declare(user32.CreateWindowExW, wt.HWND, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
         ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
         wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID)
_declare(user32.PostMessageW, wt.BOOL, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
_declare(user32.SetWindowsHookExW, wt.HHOOK, ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD)
_declare(user32.CallNextHookEx, LRESULT, wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM)
_declare(user32.GetForegroundWindow, wt.HWND)
_declare(user32.GetFocus, wt.HWND)
_declare(user32.GetDC, wt.HDC, wt.HWND)
_declare(user32.LoadCursorW, wt.HANDLE, wt.HINSTANCE, wt.LPVOID)
_declare(user32.MonitorFromWindow, wt.HMONITOR, wt.HWND, wt.DWORD)
_declare(user32.GetMonitorInfoW, wt.BOOL, wt.HMONITOR, ctypes.POINTER(MONITORINFO))
_declare(user32.GetClipboardData, wt.HANDLE, wt.UINT)
_declare(user32.SetClipboardData, wt.HANDLE, wt.UINT, wt.HANDLE)
_declare(kernel32.GetModuleHandleW, wt.HMODULE, wt.LPCWSTR)
_declare(kernel32.CloseHandle, wt.BOOL, wt.HANDLE)
_declare(kernel32.CreateMutexW, wt.HANDLE, wt.LPVOID, wt.BOOL, wt.LPCWSTR)
_declare(kernel32.GlobalAlloc, wt.HGLOBAL, wt.UINT, ctypes.c_size_t)
_declare(kernel32.GlobalLock, wt.LPVOID, wt.HGLOBAL)
_declare(kernel32.GlobalUnlock, wt.BOOL, wt.HGLOBAL)
_declare(kernel32.GlobalFree, wt.HGLOBAL, wt.HGLOBAL)

# DC と GDI オブジェクトのハンドルは、受け渡しする関数すべてで型をそろえる
_declare(user32.ReleaseDC, ctypes.c_int, wt.HWND, wt.HDC)
_declare(user32.BeginPaint, wt.HDC, wt.HWND, ctypes.POINTER(PAINTSTRUCT))
_declare(user32.DrawTextW, ctypes.c_int, wt.HDC, wt.LPCWSTR, ctypes.c_int,
         ctypes.POINTER(wt.RECT), wt.UINT)
_declare(gdi32.SelectObject, wt.HGDIOBJ, wt.HDC, wt.HGDIOBJ)
_declare(gdi32.RoundRect, wt.BOOL, wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int,
         ctypes.c_int, ctypes.c_int, ctypes.c_int)
_declare(gdi32.SetBkMode, ctypes.c_int, wt.HDC, ctypes.c_int)
_declare(gdi32.SetTextColor, wt.DWORD, wt.HDC, wt.DWORD)
_declare(gdi32.GetTextExtentPoint32W, wt.BOOL, wt.HDC, wt.LPCWSTR, ctypes.c_int,
         ctypes.POINTER(wt.SIZE))
_declare(gdi32.CreateSolidBrush, wt.HGDIOBJ, wt.DWORD)
_declare(gdi32.CreatePen, wt.HGDIOBJ, ctypes.c_int, ctypes.c_int, wt.DWORD)
_declare(gdi32.CreateFontW, wt.HGDIOBJ, *[ctypes.c_int] * 5, *[wt.DWORD] * 8, wt.LPCWSTR)
_declare(gdi32.GetStockObject, wt.HGDIOBJ, ctypes.c_int)

_window_procs: dict[str, object] = {}


def register_window_class(name: str, wnd_proc, style: int = 0) -> None:
    """ウィンドウクラスを1回だけ登録する。コールバックは GC されないよう保持する。"""
    if name in _window_procs:
        return
    callback = WNDPROC(wnd_proc)
    window_class = WNDCLASSW(
        style=style,
        lpfnWndProc=callback,
        hInstance=kernel32.GetModuleHandleW(None),
        hCursor=user32.LoadCursorW(None, IDC_ARROW),
        lpszClassName=name,
    )
    user32.RegisterClassW(ctypes.byref(window_class))
    _window_procs[name] = callback


def create_window(class_name: str, ex_style: int = 0, style: int = 0,
                  x: int = 0, y: int = 0, width: int = 0, height: int = 0, parent=None):
    """登録済みクラスのウィンドウを作る。失敗時は OSError。"""
    hwnd = user32.CreateWindowExW(
        ex_style, class_name, class_name, style, x, y, width, height,
        parent, None, kernel32.GetModuleHandleW(None), None,
    )
    if not hwnd:
        raise OSError(f"CreateWindowExW failed: {class_name} error={ctypes.get_last_error()}")
    return hwnd


def monitor_work_area(hwnd) -> tuple[int, int, int, int]:
    """hwnd に最も近いモニターの作業領域 (left, top, width, height) を返す。"""
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    monitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    user32.GetMonitorInfoW(monitor, ctypes.byref(info))
    rect = info.rcWork
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
