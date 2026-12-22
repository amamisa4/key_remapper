# key_remapper

Python 3.13 と uv で環境を管理し、exe 化せずプロジェクト専用の `.venv` で実行する。

Windowsのキーボードショートカットをリマップするスクリプト。  
低レベルキーボードフック（`WH_KEYBOARD_LL`）を使用し、OSレベルで入力を横取りする。

---

## ファイル構成

```
key_remapper/
├── main.py                  # 入口（remapper.app.main を呼ぶだけ）
├── remapper/
│   ├── app.py               # 起動処理と部品の組み立て
│   ├── keymap.py            # ショートカットの定義表
│   ├── keyboard.py          # 修飾キーの状態管理と Copilot キー
│   ├── mouse.py             # 中クリック併用のマウス操作
│   ├── hooks.py             # 低レベルフックと専用スレッド
│   ├── dispatcher.py        # 時間のかかる処理をフックの外で実行するキュー
│   ├── send_input.py        # キー送信とキー状態の取得
│   ├── window_resize.py     # ウィンドウのリサイズ
│   ├── desktop/             # 仮想デスクトップ（actions / switcher / notification）
│   ├── calc/                # 電卓（evaluator / document / clipboard / view / overlay）
│   ├── tray.py              # タスクトレイ
│   ├── session_events.py    # スリープ復帰・ロック解除の通知
│   ├── single_instance.py   # 二重起動の防止
│   ├── logger.py            # ログ
│   ├── test_mode.py         # 自動テスト用モードの判定
│   ├── keys.py              # 仮想キーコード
│   └── winapi.py, gdi.py    # 共有する Win32 の定義と描画部品
├── tests/                   # 単体テスト
├── tools/
│   ├── send_keys.py         # テスト用にキーを送り、流れたキーを観測する
│   ├── test_instance.py     # テストモードの main.py を起動・停止する
│   └── key_detector.py      # 押したキーの vk / scan code を表示する
├── .claude/skills/key-shortcut-test/  # ショートカット修正ループ用の Claude スキル
├── logs/                    # ログ
├── start_remap.ps1          # 依存確認と管理者起動
└── start_remap.bat          # ダブルクリック起動用
```

---

## キーマッピング一覧

定義は `remapper/keymap.py` にある。起動時にもこの一覧がコンソールへ出る。

| 入力 | 出力・動作 |
|------|------|
| Win + Q / Win + W | Win + Left / Right（ウィンドウを左右にスナップ） |
| Win + 半角/全角 | Win + Up（最大化） |
| Win + Shift + Z / X | Win + Shift + Left / Right（左右のモニターへ移動） |
| Alt + Q / Alt + W | 仮想デスクトップを左 / 右へ切り替え |
| Alt + Shift + Z / X | ウィンドウを左 / 右の仮想デスクトップへ移動して切り替え |
| Alt + Shift + D | ウィンドウのピン留め（全デスクトップ表示）を切り替え |
| 中クリック + 左 / 右クリック | 仮想デスクトップを左 / 右へ切り替え |
| F1（修飾キーなし） | Win + H（音声入力） |
| Alt + F1 / F2 / F3 | アクティブウィンドウを 横長 / 縦長（左寄せ） / 小 にリサイズ |
| Alt + 1 / 2 | 音量を下げる / 上げる |
| Alt + Space | 電卓オーバーレイ |
| Alt + C | Ctrl + Win + V |
| Ctrl + Space | Enter |
| Win + Esc | メディアの再生・一時停止 |
| Win + C | ブラウザで ChatGPT を開く |
| Copilot キー | 左 Alt として扱う（上の Alt のショートカットも使える） |

### 電卓オーバーレイ

電卓の表示中は、他のアプリにフォーカスがあっても `Esc` で閉じられる。Escはフォーカス先のアプリにも渡される。リマップの一時停止中はこのグローバル操作も停止する。他の場所をクリックしたときの動作は従来どおり。

`Alt + Space` で電卓を表示し、四則演算の式を入力して `Enter` または `=` で計算する。
結果表示中に演算子（`+ - * /`）を入力すると、元の数式を計算結果に置き換え、その末尾に演算子を付けて次の計算を始める。例えば `1+2 = 3` の後に `*`、`2`、`=` を入力すると `3*2 = 6` になる。
結果表示中に `Backspace` を押すと、`=` と計算結果だけを消し、左側の数式とキャレット位置は保持する。もう一度押すと通常どおり数式を1文字削除する。エラー表示も同様に消せる。
四則演算は誤差なく計算する（`0.1+0.2` は `0.3`、`1/3*3` は `1`）。割り切れない結果だけを、整数部の後ろ約20桁で丸める。式の長さは1000文字まで。
入力できる文字は半角数字、`+ - * /`、小数点、括弧のみ。アルファベットは無視する。累乗・余り・切り捨て除算は使えない。
計算結果は表示専用で、カーソル移動・削除は式だけが対象となる。式を編集すると古い結果は消える。指数表記の数値を貼り付けた場合は、通常の小数表記へ変換する。
計算結果の表示後に `Ctrl + C` を押すと、`=` の右側にある結果だけをクリップボードへコピーし、計算式エリア右端に `Copied` と一時表示する。未計算時やエラー表示時はクリップボードを変更しない。
数値をコピーして `Ctrl + V` を押すと、キャレット位置へ貼り付けられる。計算結果が表示済みの場合も、数値は `=` の左側にある式へ挿入される。桁区切りのカンマ、小数、符号、指数表記に対応し、数値以外のクリップボード内容は無視する。

---

## 動作要件

- Windows 10 / 11
- Python 3.13（`pythonw.exe` が同梱されていること）
- 管理者権限（低レベルフックの設置に必要）

`pystray`、`pillow`、`pyvda`、`pywin32` が必要。別のPython環境へ誤ってインストールしないよう、次の「初回セットアップ」に従って導入する。

---

## 起動方法

### uv setup

Windows / Python 3.13 / uv

```powershell
uv sync --locked
```

uv creates `.venv` using Python 3.13 (`.python-version`) and installs the versions
recorded in `uv.lock`. If needed, uv downloads Python. Initial setup needs network access.
On another Windows PC, copy the source, `pyproject.toml`, `uv.lock`, and `.python-version`,
then run the command above. Recreate `.venv` on each PC; do not copy it.

Use `uv add` to add dependencies and `uv lock --upgrade` to update the lockfile.
Commit the project metadata and lockfile together.

```powershell
uv run --locked python -c "import sys, pystray, PIL, pyvda, win32api; print(sys.executable)"
uv run --locked coverage run -m unittest discover -s tests -t .
uv run --locked coverage report
uv run --locked ruff check .
uv run --locked mypy
```

### 通常起動（コンソールあり・デバッグ用）

管理者権限のターミナルで実行：

```powershell
uv run --locked python main.py
```

停止は `Ctrl + C`。

### バックグラウンド起動（コンソールなし・通常使用）

`start_remap.bat` をダブルクリックする。  
UACのプロンプトが表示されるので「はい」を選択する。  
以降はタスクトレイに常駐し、バックグラウンドで動作し続ける。

`start_remap.bat` starts `.venv\Scripts\pythonw.exe` with administrator privileges.
If the virtual environment is missing or incomplete, run `uv sync --locked`.
The launcher does not fall back to another installed Python.
Launcher diagnostics are recorded in `logs/start_remap.log`;
application logs are recorded in `logs/key_remapper.log`.

---

## 停止方法

タスクトレイのアイコンを右クリックして「終了」を選ぶ。「一時停止」でリマップだけを止められる。

二重起動はできない。すでに動いているときに起動すると、ログに記録して終了する。

---

## ログオン時の自動起動設定（任意）

タスクスケジューラを使用することで、ログオン時に自動的に起動させることができる。

1. `taskschd.msc` を実行してタスクスケジューラを開く
2. 「タスクの作成」を選択
3. **全般タブ**：「最上位の特権で実行する」にチェックを入れる
4. **トリガータブ**：「ログオン時」を選択
5. **操作タブ**：
   - プログラム：`start_remap.bat` のフルパス（Pythonのパスはbatが自動解決するため、ここではbatを直接指定する）
6. **条件タブ**：「AC電源時のみ」のチェックを外す
7. 「OK」で保存

これにより、次回ログオン以降はUACプロンプトなしで自動起動する。

---

## 自動テスト（ショートカットの発火確認）

人がキーを押さなくても、ショートカットの発火を確認して修正ループを回せる。
通常運用の key_remapper を止めてから実行する（二重フックを防ぐため、動いていると起動しない）。

```powershell
.venv\Scripts\python.exe tools\test_instance.py start
.venv\Scripts\python.exe tools\send_keys.py "alt+shift+d"
.venv\Scripts\python.exe tools\test_instance.py stop
```

- `KEY_REMAPPER_TEST_MODE=1` で起動した main.py（テストモード）だけが、`send_keys.py` が目印（`dwExtraInfo`）を付けて送ったキーを実キー入力として処理する。通常起動では従来どおり注入キーを無視する。
- テストモードは管理者権限を要求せず、詳細ログ（`logs/key_remapper.log`）を有効にする。
- `send_keys.py` は流れたキーを `src=test`（送信）、`src=remapper`（main.py の変換出力）、`src=hardware`（実キーボード）で表示する。
- 管理者権限でだけ起きる不具合や実機キーボード固有の挙動は確認できない。Claude 向けの手順と注意は `.claude/skills/key-shortcut-test/SKILL.md` にある。

---

## 注意事項

- 本スクリプトはOSレベルで全キー入力を監視する。セキュリティソフトが警告を出す場合がある。
- ショートカットとして処理したキーは、押下と解放の両方をアプリへ渡さない。
- 中クリック単体および通常の左・右クリックは、そのままアプリケーションへ渡される。
- 通常は警告と例外だけを `logs/key_remapper.log` に記録する。全キーの詳細ログは `remapper/logger.py` の `ENABLE_DETAIL_LOG` を `True` にする。
