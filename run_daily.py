#!/usr/bin/env python3
"""Omni Lead Engine — daily entry point.

Run:    python run_daily.py [--dry-run] [--industries hvac,dental] [--config-dir config] [--out outputs]
Cron:   30 7 * * 1-5  cd /path && /path/.venv/bin/python run_daily.py >> logs/daily.log 2>&1
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Optional

# Allow `python run_daily.py` from anywhere
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from omni_lead import pipeline  # noqa: E402


def _parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Omni Lead Engine — daily run")
    p.add_argument("--dry-run", action="store_true", help="Don't write any outputs or state")
    p.add_argument("--industries", type=str, default="", help="Comma-separated industry keys (default: all in ICP)")
    p.add_argument("--config-dir", type=str, default=str(HERE / "config"))
    p.add_argument("--out", type=str, default=str(HERE / "outputs"))
    p.add_argument("--state", type=str, default=str(HERE / "data" / "state.sqlite"))
    p.add_argument("--log", type=str, default=str(HERE / "logs" / "daily.log"))
    p.add_argument("--verbose", "-v", action="store_true")
    p.add_argument("--push", type=str, default="", help="Optional: 'sheets' | 'notion' | 'hubspot' (no-op yet)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    log_path = Path(args.log)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handlers = [
        logging.StreamHandler(),
        logging.FileHandler(str(log_path)),
    ]
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
    )
    log = logging.getLogger("run_daily")

    industries = [s.strip() for s in args.industries.split(",") if s.strip()] or None

    log.info("=" * 60)
    log.info("Omni Lead Engine — daily run starting")
    log.info("config_dir=%s  output=%s  state=%s  dry_run=%s  industries=%s",
             args.config_dir, args.out, args.state, args.dry_run, industries or "ALL")

    result = pipeline.run(
        config_dir=Path(args.config_dir),
        output_dir=Path(args.out),
        industries=industries,
        dry_run=args.dry_run,
        state_path=Path(args.state),
    )
    log.info("Done. %d leads. Outputs: %s", result["count"], result["outputs"])
    print(json.dumps(
        {k: v for k, v in result.items() if k != "leads"},
        indent=2, default=str,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
