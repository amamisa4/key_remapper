"""
calc_overlay.py
Alt+Space で画面中央に電卓ライクな入力オーバーレイを表示するモジュール。

WindowsのEDITコントロールは可視スタイルのテーマ描画がWM_CTLCOLOREDITの
背景色指定を上書きしてしまい、狙った配色にできなかったため使わない。
テキスト・キャレットは自前でWM_PAINTに描画し、文字入力・カーソル移動・
削除もWM_CHAR/WM_KEYDOWNを自前でハンドリングする。

Enterまたは=キーで入力された式を評価し、「式 = 結果」の形で表示する。
Ctrl+Cでは表示中の結果をコピーし、Ctrl+Vではクリップボードの数値を式側へ貼り付ける。
Escキーで閉じる。

式の評価は eval() を使わず、ast モジュールで四則演算のみを許可した
安全な評価器 (safe_eval) で行う。

見た目はタスクトレイアイコン（assets/icon.svg）と同じダーク+ブルーアクセントの
配色に統一し、角丸・ドロップシャドウを付けている。

main.py（remaps.py）から呼び出して使用する。

使用例:
    import calc_overlay
    calc_overlay.toggle_overlay()   # 表示中なら閉じる、非表示なら中央に表示
"""

import ast
import ctypes
import ctypes.wintypes as wt
import operator
import re

import key_logger

user32   = ctypes.windll.user32
gdi32    = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

# ── Win32 定数 ─────────────────────────────────────────────
WS_POPUP         = 0x80000000
WS_EX_TOPMOST    = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
CS_DROPSHADOW    = 0x00020000
SW_SHOW          = 5
SW_HIDE          = 0
SWP_NOSIZE       = 0x0001
SWP_NOZORDER     = 0x0004
WM_KEYDOWN       = 0x0100
WM_CHAR          = 0x0102
WM_SETFOCUS      = 0x0007
WM_KILLFOCUS     = 0x0008
WM_ACTIVATE      = 0x0006
WM_PAINT         = 0x000F
WM_ERASEBKGND    = 0x0014
WM_TIMER         = 0x0113
WA_INACTIVE      = 0
VK_RETURN        = 0x0D
VK_ESCAPE        = 0x1B
VK_LEFT          = 0x25
VK_RIGHT         = 0x27
VK_HOME          = 0x24
VK_END           = 0x23
VK_DELETE        = 0x2E
VK_CONTROL       = 0x11
VK_C             = 0x43
VK_V             = 0x56
CF_UNICODETEXT   = 13
GMEM_MOVEABLE    = 0x0002
MONITOR_DEFAULTTONEAREST = 0x00000002
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2

WIDTH, HEIGHT = 560, 88
CORNER_RADIUS = 20
PADDING = 24
CARET_WIDTH = 2
COPY_STATUS_TIMER_ID = 1
COPY_STATUS_DURATION_MS = 1500
COPY_STATUS_WIDTH = 80

# タスクトレイアイコン（assets/icon.svg）と揃えた配色
COLOR_BG     = (0x1c, 0x1c, 0x1e)  # 背景（アイコンの背景と同色）
COLOR_ACCENT = (0x5a, 0xc8, 0xfa)  # アクセント（アイコンの青四角と同色）
COLOR_TEXT   = (0xf2, 0xf2, 0xf2)  # 入力文字

WNDPROCTYPE = ctypes.CFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

# WPARAM/LPARAM・戻り値（LRESULT等）は64bit環境で32bitに収まらない値になる
# ことがあり、argtypes/restype未指定だとctypesの既定のc_int(32bit)変換で
# OverflowErrorになるため明示的に型を指定する。
user32.DefWindowProcW.restype  = ctypes.c_ssize_t
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetClipboardData.restype = wt.HANDLE
user32.GetClipboardData.argtypes = [wt.UINT]
user32.SetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
kernel32.GlobalAlloc.restype = wt.HGLOBAL
kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalFree.restype = wt.HGLOBAL
kernel32.GlobalFree.argtypes = [wt.HGLOBAL]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style",         wt.UINT),
        ("lpfnWndProc",   WNDPROCTYPE),
        ("cbClsExtra",    ctypes.c_int),
        ("cbWndExtra",    ctypes.c_int),
        ("hInstance",     wt.HINSTANCE),
        ("hIcon",         wt.HANDLE),
        ("hCursor",       wt.HANDLE),
        ("hbrBackground", wt.HANDLE),
        ("lpszMenuName",  wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
    ]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize",    ctypes.c_ulong),
        ("rcMonitor", RECT),
        ("rcWork",    RECT),
        ("dwFlags",   ctypes.c_ulong),
    ]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [
        ("hdc",         wt.HDC),
        ("fErase",      wt.BOOL),
        ("rcPaint",     wt.RECT),
        ("fRestore",    wt.BOOL),
        ("fIncUpdate",  wt.BOOL),
        ("rgbReserved", ctypes.c_byte * 32),
    ]


# ── 安全な四則演算評価器（eval()は使わない） ─────────────────
_ALLOWED_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
}
_ALLOWED_UNARYOPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval_node(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _ALLOWED_BINOPS:
        return _ALLOWED_BINOPS[type(node.op)](_eval_node(node.left), _eval_node(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _ALLOWED_UNARYOPS:
        return _ALLOWED_UNARYOPS[type(node.op)](_eval_node(node.operand))
    raise ValueError(f"unsupported expression: {ast.dump(node)}")


def safe_eval(expr: str):
    """四則演算・括弧・単項+-のみを許可した安全な式評価。"""
    tree = ast.parse(expr, mode="eval")
    return _eval_node(tree.body)


# ── オーバーレイウィンドウ本体 ───────────────────────────────
_frame_hwnd = None
_frame_wndproc_ref = None
_font       = None
_status_font = None
_bg_brush   = None
_accent_pen = None

_result = None  # 表示専用の計算結果
_text  = ""   # 編集可能な式だけを保持する
_caret = 0    # キャレット位置（文字インデックス）
_status_text = ""  # コピー成功時などの一時ステータス


def _get_active_monitor_work_area():
    """フォアグラウンドウィンドウ（無ければマウスカーソル位置）が属する
    モニターの作業領域を返す。Returns: (left, top, width, height)"""
    hwnd = user32.GetForegroundWindow()
    hmonitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST) if hwnd else None
    if not hmonitor:
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        hmonitor = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(hmonitor, ctypes.byref(info))
    rc = info.rcWork
    return rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top


def _force_foreground(hwnd):
    """バックグラウンドプロセスからでも確実にフォーカスを奪う。
    グローバルフックから呼ぶだけでは SetForegroundWindow が
    Windowsのフォアグラウンドロックにより無視されることがあるため、
    現在のフォアグラウンドスレッドに入力キューを一時的にアタッチして奪う。"""
    fg_hwnd = user32.GetForegroundWindow()
    cur_thread_id = kernel32.GetCurrentThreadId()
    fg_thread_id = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0

    attached = False
    if fg_thread_id and fg_thread_id != cur_thread_id:
        attached = bool(user32.AttachThreadInput(fg_thread_id, cur_thread_id, True))

    user32.ShowWindow(hwnd, SW_SHOW)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)

    if attached:
        user32.AttachThreadInput(fg_thread_id, cur_thread_id, False)


def _rgb(c):
    return c[0] | (c[1] << 8) | (c[2] << 16)


# ── テキスト編集（自前実装） ───────────────────────────────
def _set_text(new_text, caret=None):
    global _text, _caret, _result
    _result = None
    _text = new_text
    _caret = len(new_text) if caret is None else max(0, min(caret, len(new_text)))
    _redraw()


def _insert_char(ch):
    if ch in ("+", "-", "*", "/") and _result is not None:
        number = _normalize_clipboard_number(_result)
        if number is not None:
            _set_text(number)
            key_logger.info("電卓: 計算結果を使って次の数式を開始しました")
    _insert_text(ch)


def _display_text():
    return _text if _result is None else f"{_text} = {_result}"


def _insert_text(text):
    """キャレット位置へ文字列をまとめて挿入する。"""
    global _text, _caret, _result
    if not text or any(ch not in "0123456789+-*/.()" for ch in text):
        return
    candidate = _text[:_caret] + text + _text[_caret:]
    if "**" in candidate or "//" in candidate:
        return
    _text = candidate
    _caret += len(text)
    _result = None
    if _frame_hwnd:
        _clear_copy_status(_frame_hwnd)
    _redraw()


_NUMBER_PATTERN = re.compile(
    r"[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+)|[0-9]+)(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?"
    r"|[+-]?\.[0-9]+(?:[eE][+-]?[0-9]+)?"
)


def _normalize_clipboard_number(clipboard_text):
    """貼り付け可能な数値なら、計算式に使える表記へ整えて返す。"""
    candidate = clipboard_text.strip()
    if not candidate or not _NUMBER_PATTERN.fullmatch(candidate):
        return None
    from decimal import Decimal
    return format(Decimal(candidate.replace(",", "")), "f")


def _read_clipboard_text(hwnd):
    """WindowsクリップボードからUnicode文字列を取得する。"""
    if not user32.OpenClipboard(hwnd):
        key_logger.warning("電卓: クリップボードを開けませんでした")
        return None

    data_handle = None
    data_pointer = None
    try:
        if not user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            key_logger.info("電卓: クリップボードにテキストがありません")
            return None
        data_handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not data_handle:
            key_logger.warning("電卓: クリップボードのテキスト取得に失敗しました")
            return None
        data_pointer = kernel32.GlobalLock(data_handle)
        if not data_pointer:
            key_logger.warning("電卓: クリップボードデータをロックできませんでした")
            return None
        return ctypes.wstring_at(data_pointer)
    finally:
        if data_pointer:
            kernel32.GlobalUnlock(data_handle)
        user32.CloseClipboard()


def _get_displayed_result(text):
    """「式 = 結果」の表示からコピー可能な結果だけを返す。"""
    separator = " = "
    if separator not in text:
        return None
    result = text.split(separator, 1)[1].strip()
    if not result or result == "エラー":
        return None
    return result


def _write_clipboard_text(hwnd, text):
    """Unicode文字列をWindowsクリップボードへ書き込む。"""
    encoded = text.encode("utf-16-le") + b"\x00\x00"
    data_handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(encoded))
    if not data_handle:
        key_logger.warning("電卓: コピー用メモリの確保に失敗しました")
        return False

    data_pointer = kernel32.GlobalLock(data_handle)
    if not data_pointer:
        kernel32.GlobalFree(data_handle)
        key_logger.warning("電卓: コピー用メモリをロックできませんでした")
        return False

    ctypes.memmove(data_pointer, encoded, len(encoded))
    kernel32.GlobalUnlock(data_handle)

    if not user32.OpenClipboard(hwnd):
        kernel32.GlobalFree(data_handle)
        key_logger.warning("電卓: コピー時にクリップボードを開けませんでした")
        return False

    transferred = False
    try:
        if not user32.EmptyClipboard():
            key_logger.warning("電卓: クリップボードを空にできませんでした")
            return False
        if not user32.SetClipboardData(CF_UNICODETEXT, data_handle):
            key_logger.warning("電卓: 計算結果をクリップボードへ設定できませんでした")
            return False
        transferred = True
        return True
    finally:
        user32.CloseClipboard()
        # SetClipboardData成功後はWindowsがメモリの所有権を持つ。
        if not transferred:
            kernel32.GlobalFree(data_handle)


def _copy_displayed_result(hwnd):
    """計算済みなら結果部分だけをクリップボードへコピーする。"""
    result = _get_displayed_result(_display_text())
    if result is None:
        key_logger.info("電卓: コピー可能な計算結果がありません")
        return
    if _write_clipboard_text(hwnd, result):
        _show_copy_status(hwnd)
        key_logger.info(f"電卓: 計算結果をコピーしました (文字数={len(result)})")


def _show_copy_status(hwnd):
    """右端にコピー完了表示を出し、一定時間後に消す。"""
    global _status_text
    _status_text = "Copied"
    user32.SetTimer(hwnd, COPY_STATUS_TIMER_ID, COPY_STATUS_DURATION_MS, None)
    _redraw()


def _clear_copy_status(hwnd):
    global _status_text
    user32.KillTimer(hwnd, COPY_STATUS_TIMER_ID)
    if _status_text:
        _status_text = ""
        _redraw()


def _paste_clipboard_number(hwnd):
    """数値を結果表示の左側（式側）へ貼り付ける。"""
    global _text, _caret
    clipboard_text = _read_clipboard_text(hwnd)
    if clipboard_text is None:
        return

    number = _normalize_clipboard_number(clipboard_text)
    if number is None:
        key_logger.info("電卓: 数値ではないクリップボード内容を無視しました")
        return

    _insert_text(number)
    key_logger.info(f"電卓: クリップボードの数値を式へ貼り付けました (文字数={len(number)})")


def _backspace():
    global _text, _caret, _result
    if _result is not None:
        _result = None
        key_logger.info("電卓: 数式を保持して計算結果を消去しました")
        _redraw()
        return
    if _caret > 0:
        _result = None
        _text = _text[:_caret - 1] + _text[_caret:]
        _caret -= 1
        _redraw()


def _delete_forward():
    global _text, _result
    if _caret < len(_text):
        _result = None
        _text = _text[:_caret] + _text[_caret + 1:]
        _redraw()


def _move_caret_to(pos):
    global _caret
    _caret = max(0, min(len(_text), pos))
    _redraw()


def _evaluate_current():
    """入力された式を評価し、「式 = 結果」の形でテキストを置き換える（式は消さない）。"""
    global _result
    text = _text.strip()
    if not text:
        return

    # 結果は別に保持し、常に編集可能な式だけを評価する。
    expr = text
    if not expr:
        return

    try:
        result = safe_eval(expr)
    except Exception:
        _result = "エラー"
        key_logger.info("電卓: 式の計算に失敗しました")
    else:
        if isinstance(result, float) and result.is_integer():
            result = int(result)
        _result = str(result)
        key_logger.info("電卓: 式を計算しました")

    _redraw()  # キャレットは式内に保持する


def _redraw():
    if _frame_hwnd:
        user32.InvalidateRect(_frame_hwnd, None, False)


# ── キャレット位置計算・描画 ──────────────────────────────────
def _text_width(hdc, text):
    size = wt.SIZE()
    gdi32.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(size))
    return size.cx


def _position_caret(hwnd):
    hdc = user32.GetDC(hwnd)
    old_font = gdi32.SelectObject(hdc, _font)
    x = PADDING + _text_width(hdc, _text[:_caret])
    gdi32.SelectObject(hdc, old_font)
    user32.ReleaseDC(hwnd, hdc)
    user32.SetCaretPos(x, (HEIGHT - 32) // 2)


def _paint_frame(hwnd):
    ps = PAINTSTRUCT()
    hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
    user32.HideCaret(hwnd)

    rc = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))

    old_brush = gdi32.SelectObject(hdc, _bg_brush)
    old_pen = gdi32.SelectObject(hdc, _accent_pen)
    gdi32.RoundRect(hdc, 0, 0, rc.right, rc.bottom, CORNER_RADIUS, CORNER_RADIUS)
    gdi32.SelectObject(hdc, old_pen)
    gdi32.SelectObject(hdc, old_brush)

    gdi32.SetBkMode(hdc, 1)  # TRANSPARENT
    gdi32.SetTextColor(hdc, _rgb(COLOR_TEXT))
    old_font = gdi32.SelectObject(hdc, _font)
    status_space = COPY_STATUS_WIDTH if _status_text else 0
    text_rc = wt.RECT(PADDING, 0, rc.right - PADDING - status_space, rc.bottom)
    DT_LEFT, DT_RIGHT, DT_VCENTER, DT_SINGLELINE = 0x0, 0x2, 0x4, 0x20
    user32.DrawTextW(hdc, _display_text(), -1, ctypes.byref(text_rc), DT_LEFT | DT_VCENTER | DT_SINGLELINE)
    gdi32.SelectObject(hdc, old_font)

    if _status_text:
        gdi32.SetTextColor(hdc, _rgb(COLOR_ACCENT))
        old_status_font = gdi32.SelectObject(hdc, _status_font)
        status_rc = wt.RECT(rc.right - PADDING - COPY_STATUS_WIDTH, 0, rc.right - PADDING, rc.bottom)
        user32.DrawTextW(
            hdc, _status_text, -1, ctypes.byref(status_rc),
            DT_RIGHT | DT_VCENTER | DT_SINGLELINE,
        )
        gdi32.SelectObject(hdc, old_status_font)

    user32.EndPaint(hwnd, ctypes.byref(ps))

    if user32.GetFocus() == hwnd:
        _position_caret(hwnd)
        user32.ShowCaret(hwnd)


def _frame_wnd_proc(hwnd, msg, wparam, lparam):
    if msg == WM_ACTIVATE:
        if (wparam & 0xFFFF) == WA_INACTIVE:
            user32.ShowWindow(hwnd, SW_HIDE)
        return 0
    if msg == WM_SETFOCUS:
        user32.CreateCaret(hwnd, None, CARET_WIDTH, 32)
        _position_caret(hwnd)
        user32.ShowCaret(hwnd)
        return 0
    if msg == WM_KILLFOCUS:
        user32.HideCaret(hwnd)
        user32.DestroyCaret()
        return 0
    if msg == WM_ERASEBKGND:
        return 1  # WM_PAINTでまとめて塗るため既定の消去はしない
    if msg == WM_PAINT:
        _paint_frame(hwnd)
        return 0
    if msg == WM_TIMER and wparam == COPY_STATUS_TIMER_ID:
        _clear_copy_status(hwnd)
        return 0
    if msg == WM_KEYDOWN:
        if wparam == VK_C and user32.GetKeyState(VK_CONTROL) & 0x8000:
            _copy_displayed_result(hwnd)
            return 0
        if wparam == VK_V and user32.GetKeyState(VK_CONTROL) & 0x8000:
            _paste_clipboard_number(hwnd)
            return 0
        if wparam == VK_RETURN:
            _evaluate_current()
            return 0
        if wparam == VK_ESCAPE:
            hide_overlay()
            return 0
        if wparam == VK_LEFT:
            _move_caret_to(_caret - 1)
            return 0
        if wparam == VK_RIGHT:
            _move_caret_to(_caret + 1)
            return 0
        if wparam == VK_HOME:
            _move_caret_to(0)
            return 0
        if wparam == VK_END:
            _move_caret_to(len(_text))
            return 0
        if wparam == VK_DELETE:
            _delete_forward()
            return 0
        return 0
    if msg == WM_CHAR:
        ch = wparam
        if ch in (0x0D, 0x1B):  # Enter/Esc（WM_KEYDOWN側で処理済み、ビープ音だけ防ぐ）
            return 0
        if ch == ord("="):
            _evaluate_current()
            return 0
        if ch == 0x08:  # Backspace
            _backspace()
            return 0
        if ch >= 0x20:  # 制御文字以外の printable
            _insert_char(chr(ch))
            return 0
        return 0
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


def _ensure_window():
    global _frame_hwnd, _frame_wndproc_ref, _font, _status_font, _bg_brush, _accent_pen
    if _frame_hwnd:
        return

    hinstance = kernel32.GetModuleHandleW(None)
    class_name = "KeyRemapperCalcOverlay"

    _bg_brush   = gdi32.CreateSolidBrush(_rgb(COLOR_BG))
    _accent_pen = gdi32.CreatePen(0, 2, _rgb(COLOR_ACCENT))  # PS_SOLID, 2px
    _font = gdi32.CreateFontW(
        -28, 0, 0, 0, 500, 0, 0, 0,
        1, 0, 0, 0, 0, "Yu Gothic UI",
    )
    _status_font = gdi32.CreateFontW(
        -16, 0, 0, 0, 600, 0, 0, 0,
        1, 0, 0, 0, 0, "Yu Gothic UI",
    )

    _frame_wndproc_ref = WNDPROCTYPE(_frame_wnd_proc)
    wc = WNDCLASSW()
    wc.style         = CS_DROPSHADOW
    wc.lpfnWndProc   = _frame_wndproc_ref
    wc.hInstance     = hinstance
    wc.hbrBackground = None
    wc.hCursor       = user32.LoadCursorW(None, 32512)  # IDC_ARROW
    wc.lpszClassName = class_name
    user32.RegisterClassW(ctypes.byref(wc))

    _frame_hwnd = user32.CreateWindowExW(
        WS_EX_TOPMOST | WS_EX_TOOLWINDOW,
        class_name, class_name,
        WS_POPUP,
        0, 0, WIDTH, HEIGHT,
        None, None, hinstance, None,
    )

    # Windows 11: ウィンドウ自体の角も丸める（非対応環境では無視）
    try:
        pref = ctypes.c_int(DWMWCP_ROUND)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            _frame_hwnd, DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(pref), ctypes.sizeof(pref),
        )
    except OSError:
        pass


def show_overlay():
    """オーバーレイを画面中央に表示し、入力にフォーカスする。"""
    _ensure_window()

    mon_left, mon_top, mon_w, mon_h = _get_active_monitor_work_area()
    x = mon_left + (mon_w - WIDTH) // 2
    y = mon_top + (mon_h - HEIGHT) // 2
    user32.SetWindowPos(_frame_hwnd, None, x, y, 0, 0, SWP_NOSIZE | SWP_NOZORDER)

    _clear_copy_status(_frame_hwnd)
    _set_text("")
    _force_foreground(_frame_hwnd)
    user32.SetFocus(_frame_hwnd)


def hide_overlay():
    """オーバーレイを非表示にする。"""
    if _frame_hwnd:
        _clear_copy_status(_frame_hwnd)
        user32.ShowWindow(_frame_hwnd, SW_HIDE)


def is_visible() -> bool:
    return bool(_frame_hwnd) and bool(user32.IsWindowVisible(_frame_hwnd))


def toggle_overlay():
    """表示中なら閉じる、非表示なら画面中央に表示する。"""
    if is_visible():
        hide_overlay()
    else:
        show_overlay()
