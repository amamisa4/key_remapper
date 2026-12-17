"""
test_mode.py
自動テスト用の動作モード判定。環境変数 KEY_REMAPPER_TEST_MODE=1 のときだけ有効。

テストモードでの動作:
  - 管理者権限なしでも起動できる（UACなしで修正ループを回すため）
  - tools/send_keys.py が送った注入キー（dwExtraInfo が TEST_INPUT_MAGIC）を
    実キー入力として処理する。それ以外の注入キーは通常どおり無視する
  - ログを有効にする（key_logger 側で参照）

通常起動（環境変数なし）では、どの動作も変わらない。
"""

import os

TEST_INPUT_MAGIC = 0x4B52544D  # "KRTM" : テスト用に注入したキーの目印

ENV_NAME = "KEY_REMAPPER_TEST_MODE"


def is_test_mode() -> bool:
    return os.environ.get(ENV_NAME) == "1"


def is_test_input(extra_info: int) -> bool:
    """テストモード中に、tools/send_keys.py が送ったキーかどうかを返す。"""
    return is_test_mode() and extra_info == TEST_INPUT_MAGIC
