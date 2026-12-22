"""PyInstaller 运行时钩子：无控制台 exe 下保证 stdout/stderr 可写。"""

import os
import sys

if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")
