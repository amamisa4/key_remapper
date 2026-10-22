# key_remapper

exe化とターミナルを表示しない自動起動への移行計画は [EXE_REFACTORING_PLAN.md](EXE_REFACTORING_PLAN.md) を参照。現時点では計画のみで、起動方法は従来のまま。

Windowsのキーボードショートカットをリマップするスクリプト。  
低レベルキーボードフック（`WH_KEYBOARD_LL`）を使用し、OSレベルで入力を横取りする。

---

## ファイル構成

```
key_remapper/
├── main.py             # メインスクリプト
├── virtual_desktop.py  # 仮想デスクトップ操作モジュール
├── window_resize.py    # ウィンドウリサイズモジュール
├── calc_overlay.py     # 電卓オーバーレイモジュール
├── logs/               # 詳細な実行ログ
├── start_remap.ps1     # Python検出・依存確認・管理者起動
└── start_remap.bat     # ダブルクリック起動用
```

---

## キーマッピング一覧

| 入力 | 出力 | 用途 |
|------|------|------|
| Win + Q | Win + Left | ウィンドウを左にスナップ |
| Win + W | Win + Right | ウィンドウを右にスナップ |
| Win + Shift + Z | Win + Shift + Left | ウィンドウを左モニターへ移動 |
| Win + Shift + X | Win + Shift + Right | ウィンドウを右モニターへ移動 |
| Alt + A | ← | 左矢印 |
| Alt + S | → | 右矢印 |
| Alt + Q | - | 仮想デスクトップを左へ切り替え |
| Alt + W | - | 仮想デスクトップを右へ切り替え |
| Alt + Shift + Z | - | ウィンドウを左の仮想デスクトップへ移動して切り替え |
| Alt + Shift + X | - | ウィンドウを右の仮想デスクトップへ移動して切り替え |
| Alt + Shift + D | - | ウィンドウのピン留め（全デスクトップ表示）を切り替え |
| 中クリック + 左クリック | - | 仮想デスクトップを左へ切り替え |
| 中クリック + 右クリック | - | 仮想デスクトップを右へ切り替え |
| Alt + C | Ctrl + Win + V | クリップボード履歴を開く |
| F1 | Win + H | 音声入力 |
| Win + Esc | Media Play/Pause | 再生・一時停止 |
| Ctrl + Space | Enter | Enterキー |
| Alt + Space | 電卓オーバーレイ | 四則演算、結果のコピー、数値の貼り付け |
| Win + C | ブラウザで ChatGPT を開く | https://chatgpt.com/ |
| Win + Y | ブラウザで YouTube を開く | https://www.youtube.com/ |

### 電卓オーバーレイ

電卓の表示中は、他のアプリにフォーカスがあっても `Esc` で閉じられる。Escはフォーカス先のアプリにも渡される。リマップの一時停止中はこのグローバル操作も停止する。他の場所をクリックしたときの動作は従来どおり。

`Alt + Space` で電卓を表示し、四則演算の式を入力して `Enter` または `=` で計算する。
計算結果の表示後に `Ctrl + C` を押すと、`=` の右側にある結果だけをクリップボードへコピーし、計算式エリア右端に `Copied` と一時表示する。未計算時やエラー表示時はクリップボードを変更しない。
数値をコピーして `Ctrl + V` を押すと、キャレット位置へ貼り付けられる。計算結果が表示済みの場合も、数値は `=` の左側にある式へ挿入される。桁区切りのカンマ、小数、符号、指数表記に対応し、数値以外のクリップボード内容は無視する。

---

## 動作要件

- Windows 10 / 11
- Python 3.x（`pythonw.exe` が同梱されていること）
- 管理者権限（低レベルフックの設置に必要）

`pystray`、`pillow`、`pyvda`、`pywin32` が必要。別のPython環境へ誤ってインストールしないよう、次の「初回セットアップ」に従って導入する。

---

## 起動方法

### 初回セットアップ（必須）

`start_remap.bat` が選ぶPython環境と同じ環境へ、`requirements.txt` の依存ライブラリをインストールする。

1. PowerShellを開き、このフォルダへ移動する。
2. `pyw` または `py -3` が使える場合（検出優先順位の1または2）は、次を実行する。

```powershell
py -3 -m pip install -r .\requirements.txt
```

3. `py` がなく、PATH上の `pythonw.exe` が選ばれる場合（検出優先順位の3）は、まず使用される場所を確認する。

```powershell
where.exe pythonw.exe
```

表示された最初の `pythonw.exe` と同じフォルダにある `python.exe` を指定してインストールする。たとえば、表示結果が `C:\Python314\pythonw.exe` なら次のとおり。

```powershell
& "C:\Python314\python.exe" -m pip install -r .\requirements.txt
```

インストール後、同じPythonで4ライブラリを読み込めることを確認できる。

```powershell
py -3 -c "import pystray, PIL, pyvda, win32api; print('OK')"
```

PATH上のPythonを使う場合は、この確認コマンドでも `py -3` の代わりに対象の `python.exe` のフルパスを指定する。`pillow` のimport名は `PIL`、`pywin32` の確認に使うimport名は `win32api` である。

依存ライブラリが選択先に入っていない場合、`start_remap.bat` はエラーを表示し、`logs/start_remap.log` に詳細を記録して終了する。

### 通常起動（コンソールあり・デバッグ用）

管理者権限のターミナルで実行：

```powershell
python main.py
```

停止は `Ctrl + C`。

### バックグラウンド起動（コンソールなし・通常使用）

`start_remap.bat` をダブルクリックする。  
UACのプロンプトが表示されるので「はい」を選択する。  
以降はタスクトレイに常駐し、バックグラウンドで動作し続ける。

`start_remap.bat` はPythonの実行ファイルパスをハードコードせず、以下の順でその場のPC環境から自動解決する（別PCへ持って行っても変更不要）:

1. `pyw`（公式Pythonインストーラが入れるランチャー。バージョン・インストール場所非依存）
2. `py -3` でデフォルトのPythonの場所を特定し、同フォルダの `pythonw.exe`
3. `PATH` 上に見つかった最初の `pythonw.exe`（フォールバック。複数環境がある場合は意図しないものが選ばれる可能性あり）

いずれも見つからない場合は、ダブルクリックで見落とさないようエラーメッセージを表示して一時停止する。

`pythonw.exe` はコンソールウィンドウを生成しないPython実行ファイルで、`python.exe` と同じフォルダに同梱されている。

検出結果や依存確認、UACのキャンセルを含む起動失敗の詳細は `logs/start_remap.log` に追記される。アプリ本体の既存ログ `logs/key_remapper.log` とは分離されている。

---

## 停止方法

タスクマネージャーを開き、`pythonw.exe` のプロセスを終了する。

```
Ctrl + Shift + Esc → 詳細 → pythonw.exe → タスクの終了
```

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

## 注意事項

- 本スクリプトはOSレベルで全キー入力を監視する。セキュリティソフトが警告を出す場合がある。
- `Win + C` および `Win + Y` はブラウザを起動するため、`subprocess` を使用している。
- リマップ対象キーのキーアップイベントはOSに渡さず破棄する設計になっている。
- 中クリック単体および通常の左・右クリックは、そのままアプリケーションへ渡される。
- 詳細な実行ログは `logs/key_remapper.log` に出力される。


## exe化
以下をbatにして起動
@echo off
powershell -Command "Start-Process '%~dp0dist\KeyRemapper.exe' -Verb RunAs"
