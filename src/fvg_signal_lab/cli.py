"""Command line: fvg-lab run config.yaml"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from fvg_signal_lab.config import load_config
from fvg_signal_lab.run import run


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fvg-lab")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="run one strategy config")
    run_parser.add_argument("config", type=Path)
    run_parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    args = parser.parse_args(argv)

    try:
        folder, result = run(load_config(args.config), args.runs_dir)
    except (ValueError, OSError) as error:  # ConfigError is a ValueError
        print(f"error: {error}", file=sys.stderr)
        return 1

    pnl = result.trades["pnl"]
    print(f"setups   {len(result.setups)}")
    for status, count in result.setups["status"].value_counts().items():
        print(f"  {status:<14}{count}")
    print(f"trades   {len(pnl)}")
    if len(pnl):
        print(f"winners  {(pnl > 0).mean():.1%}")
        print(f"net pnl  ${pnl.sum():,.2f}")
    print(f"saved to {folder}")
    return 0
