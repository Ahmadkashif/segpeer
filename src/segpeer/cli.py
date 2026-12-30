"""Command line: latest, firm, drops, study, demo."""
import argparse
import sys
from pathlib import Path

import numpy as np

from .drops import find_drops
from .panel import load, month_name, save_json
from .sheets import CLASSES
from .study import examples, forecasts, latest, run


def percent(v: float | None) -> str:
    return "-" if v is None or not np.isfinite(v) else f"{v:.1%}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="segpeer", description="How much spare money US futures brokers hold for customers.")
    parser.add_argument("--data", type=Path, default=Path("data/reports"))
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("latest", help="newest month, thinnest cushion first")
    p.add_argument("--kind", choices=CLASSES, default="futures")
    p.add_argument("--top", type=int, default=15)
    p = commands.add_parser("firm", help="one broker, all customer classes")
    p.add_argument("name")
    p = commands.add_parser("drops", help="unusual falls")
    p.add_argument("--months", type=int, default=12, help="how far back to look")
    p = commands.add_parser("study", help="replay past months and measure")
    p.add_argument("--save", action="store_true", help="write study/results.json and examples/histories.json")
    commands.add_parser("demo", help="offline demo from the shipped examples")
    args = parser.parse_args(argv)
    if args.command == "demo":
        from .demo import run_demo
        return run_demo(Path.cwd())
    try:
        panel = load(args.data)
    except (FileNotFoundError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    if args.command == "study":
        result = run(panel)
        show_study(result)
        if args.save:
            save_json(Path("study/results.json"), result)
            save_json(Path("examples/histories.json"), examples(panel, forecasts(panel)))
        return 0
    made = forecasts(panel)
    if args.command == "latest":
        rows = latest(panel, made, args.kind)
        print(f"{CLASSES[args.kind]}, {month_name(panel.start + panel.months - 1)}: spare money as a share of what is owed to customers\n")
        print(f"{'broker':<44}{'now':>8}{'target':>8}   next month, 9 times in 10")
        for r in rows[:args.top]:
            print(f"{r['firm'][:43]:<44}{percent(r['cushion']):>8}{percent(r['target']):>8}   {percent(r['low'])} to {percent(r['high'])}")
        return 0
    if args.command == "firm":
        hits = [i for i, n in enumerate(panel.firms) if args.name.lower() in n.lower()]
        if not hits:
            print(f"no broker matches {args.name!r}", file=sys.stderr)
            return 1
        for i in hits:
            print(panel.firms[i])
            for c, label in CLASSES.items():
                row = next((r for r in latest(panel, made, c) if r["firm"] == panel.firms[i]), None)
                print(f"  {label:<16}" + (f"{percent(row['cushion'])} spare on ${row['required'] / 1e6:,.0f}m, target {percent(row['target'])}, "
                                          f"next month {percent(row['low'])} to {percent(row['high'])}" if row else "nothing, or under $1m"))
        return 0
    for c, label in CLASSES.items():
        d = panel.data[c]
        for f in find_drops(panel.cushion(c), made[c], d["held"], d["required"], panel.months - args.months):
            print(f"{month_name(panel.start + f.month)}  {label:<16}{panel.firms[f.firm][:40]:<41}{percent(f.before)} to {percent(f.after)}  "
                  f"{'many brokers fell' if f.broad else 'this broker'}; {f.cause}")
    return 0


def show_study(result: dict) -> None:
    print(f"{result['months'][0]} to {result['months'][1]}, tested from {result['test_from']}\n")
    for c, rows in result["ranges"].items():
        print(f"{CLASSES.get(c, 'All classes')}: {rows['forecasts']} forecasts")
        for name, m in rows.items():
            if name != "forecasts" and m:
                print(f"  {name:<26} penalty {m['penalty']:.3f}  low end {m['low_end_penalty']:.3f}  inside range {m['inside_90']:.1%}  below it {m['below_low_end']:.1%}")
    print("\nFalls:", result["drops"])
    print("Month ends:", result["month_end_reports"])
