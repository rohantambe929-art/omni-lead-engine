#!/usr/bin/env python3
"""Quick syntax check for all .py files in the project."""

import compileall
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

ok = compileall.compile_dir(str(ROOT), quiet=1, force=True)
sys.exit(0 if ok else 1)
