# Key Remapper exe化・無表示自動起動 リファクタリング計画

作成日: 2026-10-07

## 1. 目的と完了条件

Windowsへのログオン時に、ユーザー操作なしで Key Remapper を起動し、起動途中のターミナルを表示しない。既存のキー割り当て、マウス操作、電卓、仮想デスクトップ操作、トレイメニューを維持する。

- 通常の実行に、外部のPythonインストールや依存ライブラリのインストールを必要としない。
- ログオン時にターミナル、UAC確認、正常起動通知が出ない。
- トレイから一時停止・再開・終了でき、二重起動しない。
- 起動失敗を永続ログで確認できる。

本書は実装計画。今回の作業ではexeの生成、アプリコードの変更、自動起動設定の変更は行わない。

## 2. 現状調査

実機で確認した自動起動設定:

| 項目 | 現在の値 |
|---|---|
| タスク名 | `\remap` |
| 起動契機 | ログオン時 |
| 実行ユーザー | `amami` |
| ログオン方式 | Interactive |
| 実行権限 | Highest |
| 起動先 | `C:\Users\amami\myapps\key_remapper\start_remap.bat` |
| 作業ディレクトリ | `C:\Users\amami\myapps\key_remapper` |
| 実行時間制限 | 72時間 |
| バッテリー条件 | 起動禁止・切替時停止ともに無効 |

ユーザーのスタートアップフォルダには、調査時点で本アプリのショートカットはなかった。自動起動は上記タスクで行われている。

起動経路は `タスク → bat → powershell.exe → Python検出・依存確認 → RunAs → pythonw/pyw → main.py`。batとPowerShellはコンソールを生成するため、ここが一時的な管理者ターミナル表示の有力な原因。ログオン時の表示そのものは未再現。

exe化に関係する既存実装:

- `main.py` は管理者権限を検査し、不足時にはprintして終了する。
- `key_logger.py` はimport時に、ソース隣のlogsへ書き込み、毎回ログを上書きする。標準出力へのハンドラーも常に作る。
- トレイ画像は `__file__` 基準の `assets/icon.png` を読む。
- `Win+C` は `subprocess.Popen(..., shell=True)` でブラウザを開く。起動後にもシェルの表示が発生し得る。
- README末尾の「exe化」はbatからPowerShellを呼ぶ案であり、今回の目的を満たさない。ビルド定義も未整備。

## 3. 採用方針

### 実行形式

PyInstallerの **onedir + windowed（console=False）** を第一案とする。出力は `dist/KeyRemapper/KeyRemapper.exe` と同梱ファイル。利用者はexeから起動でき、外部Pythonは不要。開発言語はPythonを維持し、ランタイムを配布物に同梱する。

「exeで起動できること」と「配布物が単一ファイルであること」は別の要件。常駐アプリでは、毎回一時展開するonefileより、onedirで検証・運用する方針とする。特にPyInstaller公式は管理者権限でのonefile実行を推奨していないため、本件ではonefileを採用しない。

### 自動起動と権限

既存の `\remap` タスクの操作を、exeの絶対パスに直接変更する。bat、PowerShell、Pythonランチャーを通常起動経路から外す。

- 実行ユーザー `amami`、ログオン時トリガー、最上位の特権を維持する。
- 「ユーザーがログオンしているときのみ実行する」を維持する。トレイ・入力フックをユーザーの対話セッションで動かす。
- SYSTEMや非対話サービスへの移行は行わない。
- 常駐用に実行時間制限を無制限に変更する。現状の72時間で停止する可能性を解消する。
- タスクの多重起動設定は新規インスタンスを開始しない設定にする。
- タスクから得た管理者権限で起動し、アプリ内部で毎回RunAsを呼ばない。

exe化だけでUACがなくなるわけではない。タスクの登録・変更時は管理者権限が必要。通常のログオン時は登録済みのタスクで昇格する。手動でexeをダブルクリックする場合は、管理者要求マニフェストによるUAC確認を許容する。

現在の管理者権限前提を維持する。READMEの「低レベルフックの設置に必須」という説明は見直し、管理者アプリへのSendInputにUIPIの制約があることと、アプリ自身が管理者権限を要求することを説明する。

## 4. 実装する変更

| 対象 | 変更内容 | 目的 |
|---|---|---|
| `app_entry.py`（新規） | ログ初期化、二重起動防止、アプリimport、例外処理を順に実施 | import時の失敗も記録する |
| `runtime_paths.py`（新規） | 読み取り用リソースと書き込み用ログのパスを分離 | frozen環境・任意の作業ディレクトリに対応 |
| `key_logger.py` | 明示的初期化、追記・ローテーション、標準出力がある時のみコンソール出力 | windowed環境でのログ障害と履歴消失を防ぐ |
| `main.py` | 起動・終了・失敗のprintをログ化し、起動処理を入口から呼べる構成にする | 非表示実行の診断を可能にする |
| `main.py`のURL起動 | `os.startfile(URL)`等でシェルなしに開き、失敗を記録 | 子プロセスのコンソール表示を避ける |
| 単一起動モジュール（新規） | ユーザーセッション内のWindows名前付きmutexを保持 | タスクと手動起動の重複を防ぐ |
| `KeyRemapper.spec`（新規） | GUI形式、同梱画像、exeアイコン、管理者要求を定義 | 再現可能なexe生成 |
| `pyproject.toml` / `uv.lock`（新規） | 実行依存とビルド依存を分離・固定 | 開発PCの別Pythonへの依存をなくす |
| `tools/build_exe.ps1`（新規） | uv経由でWindows上のビルドを実行 | ビルド操作を再現可能にする |
| `tools/update_startup.ps1`（新規） | 現タスクのXML保存、exe検証、操作変更、復旧手順 | 安全に自動起動を切り替える |
| `README.md` | 配布物からの起動・停止・ログ・開発・復旧を説明 | 実装と利用手順を一致させる |

ログは `%LOCALAPPDATA%/KeyRemapper/logs/` を標準保存先とする。バンドル内・一時展開先には書かない。起動日時、版、exeパス、権限、フック設置結果、トレイ初期化結果、終了理由、例外を記録する。入力内容の新たな全量記録は追加しない。

ログ初期化失敗時は代替保存先を試し、診断不能なまま動作を続けない。通常起動は無表示とし、致命的な失敗のみ簡潔なWindowsメッセージと診断場所を表示する。未処理例外とスレッド例外も捕捉する。

mutexはロガーやフックより先に取得し、既存インスタンスがあれば正常終了する。ctypesのHANDLE型・引数型を明示し、終了時に解放する。フック・トレイ初期化の途中で失敗した場合も、取得済みリソースを解放する。

画像はバンドル内の `assets/icon.png` を読み取る。exe用ICOを生成し、ビルド定義に含める。pystrayのWindowsバックエンド、Pillow、pyvda、pywin32の動的importやDLLが同梱されているか、ビルド警告と実機動作で確認する。hidden importsは不足が確認されたものだけ追加する。

キー割り当てやフックの判断ロジックを大規模に分割する作業は今回の対象外。exe化に必要な起動・パス・ログの責任を分離する。

## 5. 作業順序

1. **現状保全**: 既存テスト、依存バージョン、起動ログを確認し、`\remap` のXMLを保存する。現行の動作を基準にする。
2. **非表示実行の準備**: 入口・パス・ログ・mutexを実装。ブラウザ起動のシェルを除去し、フックの後始末を確認する。
3. **ビルド定義**: uv環境とlock、spec、ビルドスクリプトを作成。Windowsの64bit環境でonedir/windowed版を生成する。グローバルpipは使わない。
4. **exe単体検証**: 管理者権限で起動し、通常操作・ログ・異常時を確認する。作業ディレクトリがプロジェクト以外でも動作することを確認する。
5. **配置と切替**: 検証済み配布物全体を固定パスへ配置し、旧プロセスを終了後にタスクの起動先を変更する。開発用distへの直接依存を避け、例えば `%LOCALAPPDATA%/Programs/KeyRemapper/KeyRemapper.exe` を使う。配置先の書き込み権限と更新運用を確認する。
6. **ログオン検証**: タスクからの起動、実際のログオフ・ログオン、再起動後の無表示起動を確認する。再起動はユーザーの作業状況に合わせて実施する。
7. **文書更新**: 実装に合わせてREADMEを更新し、旧bat/ps1は移行期間中のみ復旧用として残す。

## 6. 検証と受け入れ基準

- 既存の `tests/test_calc_overlay.py`、`test_mouse_gestures.py`、`test_main_mouse_hook.py` が通る。
- パス解決、標準出力なしでのログ、ローテーション、重複起動終了を必要な範囲で検証する。
- ログオン後、ターミナル・UAC・正常起動ダイアログが一度も出ず、トレイとフックが有効になる。
- exeのダブルクリックではUAC確認後にトレイ常駐する。2回目の起動でフックが重複しない。
- キーリマップ、マウスによるデスクトップ切替、ウィンドウ移動・ピン留め、電卓とコピー・貼り付け、一時停止・再開・終了を確認する。
- Win+Cのブラウザ起動でもターミナルが出ない。READMEに記載されている他のURLショートカットはコードと照合する。
- 管理者アプリを対象とする入力、スリープ復帰、ロック解除、Explorer再起動後のトレイを確認する。
- 外部Pythonに依存しないことは、Python未導入のWindows検証環境で確認する。開発PCだけでの確認をその代替としない。
- 画像・依存DLL不足や初期化失敗時に診断を残せる。正常終了でフックが解除される。
- タスクの実行時間制限が無制限であり、バッテリーでも起動・継続できる。

## 7. 更新・復旧

タスク変更前にXMLと旧配布物を保存する。更新時はトレイから終了させ、配布物全体を置き換えて再起動する。実行中のexeやDLLは上書きしない。

失敗時は新exeを終了し、保存したタスクXMLを復元して旧 `start_remap.bat` 経路へ戻す。旧プロセスと新プロセスを同時に常駐させない。自動更新やインストーラーの作成は別途必要になった時に検討する。

## 8. 参照

- [PyInstaller: Using PyInstaller](https://pyinstaller.org/en/stable/usage.html) — windowed、ビルドオプション、管理者要求。
- [PyInstaller: Operating Mode](https://pyinstaller.org/en/stable/operating-mode.html) — onedir/onefile、管理者権限でのonefileに関する注意。
- [PyInstaller: Runtime Information](https://pyinstaller.org/en/stable/runtime-information.html) — バンドル内のリソースパス。
- [PyInstaller: Common Issues and Pitfalls](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html) — windowed環境の標準入出力。
- [Microsoft: Security Contexts for Tasks](https://learn.microsoft.com/en-us/windows/win32/taskschd/security-contexts-for-running-tasks) — 対話ログオンと実行権限。
- [Microsoft: SendInput](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-sendinput) — UIPIによる入力制限。
