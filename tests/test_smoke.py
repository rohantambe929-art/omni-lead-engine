"""Smoke test: end-to-end pipeline runs without errors using a tiny ICP.

Run:
    python -m tests.test_smoke
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from omni_lead import pipeline  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "outputs"
        state = Path(tmp) / "state.sqlite"
        result = pipeline.run(
            config_dir=HERE / "config",
            output_dir=out,
            industries=["hvac"],
            dry_run=True,
            state_path=state,
        )
        print(json.dumps(
            {k: v for k, v in result.items() if k != "leads"},
            indent=2, default=str,
        ))
        if not isinstance(result["count"], int):
            print("FAIL: count not int")
            return 1
        if result["count"] < 0:
            print("FAIL: count negative")
            return 1
        print(f"\nOK: pipeline ran end-to-end. {result['count']} leads discovered (dry-run).")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
