# SPDX-License-Identifier: MIT
"""Command line interface for Retainer Scope Guard."""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .core import audit, read_scope_csv, read_work_csv, render_csv, render_json, render_text

EXAMPLE_SCOPE = Path(__file__).resolve().parent.parent / "examples" / "scope.csv"
EXAMPLE_WORK = Path(__file__).resolve().parent.parent / "examples" / "work.csv"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="retainer-scope-guard",
        description="Audit agency retainer scope creep from two CSV files.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("audit", "demo"):
        cmd = sub.add_parser(name)
        if name == "audit":
            cmd.add_argument("--scope", required=True)
            cmd.add_argument("--work", required=True)
        cmd.add_argument("--month", default="2026-12", help="YYYY-MM")
        cmd.add_argument("--as-of", default=None, help="YYYY-MM-DD")
        cmd.add_argument("--format", choices=("text", "json", "csv"), default="text")
        cmd.add_argument("--lang", choices=("en", "bn"), default="en")
        cmd.add_argument("--creep-warn-pct", type=float, default=15.0)
        cmd.add_argument("--strict", action="store_true",
                         help="exit 2 when any client is CREEP or UNAPPROVED_EXTRA")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    scope_path = EXAMPLE_SCOPE if args.command == "demo" else args.scope
    work_path = EXAMPLE_WORK if args.command == "demo" else args.work
    try:
        report = audit(read_scope_csv(scope_path), read_work_csv(work_path),
                       month=args.month,
                       as_of=date.fromisoformat(args.as_of) if args.as_of else None,
                       creep_warn_pct=args.creep_warn_pct)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(render_json(report))
    elif args.format == "csv":
        print(render_csv(report), end="")
    else:
        print(render_text(report, lang=args.lang))
    if args.strict and any(c.verdict in ("CREEP", "UNAPPROVED_EXTRA") for c in report.clients):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
