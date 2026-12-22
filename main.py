"""key_remapper の入口。処理は remapper パッケージにある。

通常は start_remap.bat をダブルクリックして管理者権限で起動する。
"""

import sys

from remapper.app import main

if __name__ == "__main__":
    sys.exit(main())
