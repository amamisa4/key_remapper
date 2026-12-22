"""タスクトレイのアイコンとメニュー。"""

import os
from collections.abc import Callable

import pystray
from PIL import Image

_ICON_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "assets", "icon.png")
_UID = 0x4B52  # "KR"


def _set_fixed_uid(icon) -> None:
    """pystray は uID を hID という名前で渡すため常に 0 になる。

    同じ pythonw.exe の別の常駐アプリと格納・並び替えが連動するので差し替える。
    """
    original = icon._message

    def message(code, flags, **kwargs):
        kwargs.setdefault("uID", _UID)
        return original(code, flags, **kwargs)

    icon._message = message


def _setup(icon) -> None:
    _set_fixed_uid(icon)
    icon.visible = True


def start(is_paused: Callable[[], bool], toggle_pause: Callable[[], None],
          exit_app: Callable[[], None]):
    """専用スレッドでアイコンを表示し、pystray.Icon を返す。"""

    def on_toggle(icon, item):
        toggle_pause()
        icon.update_menu()

    def on_exit(icon, item):
        exit_app()

    menu = pystray.Menu(
        pystray.MenuItem(lambda item: "再開" if is_paused() else "一時停止", on_toggle),
        pystray.MenuItem("終了", on_exit),
    )
    icon = pystray.Icon("key_remapper", Image.open(_ICON_PATH), "key_remapper", menu)
    icon.run_detached(setup=_setup)
    return icon
