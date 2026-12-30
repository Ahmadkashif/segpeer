"""Offline demo: four real histories and the measured results, as text and as one web page."""
import json
import sys
from importlib.resources import files
from pathlib import Path


def text(shown: dict, study: dict) -> str:
    lines = [f"Spare money held for US futures customers, {shown['month']}:", ""]
    for h in shown["histories"]:
        lines.append(f"{h['firm']} ({h['label']})")
        lines.append(f"  now {h['cushion'][-1]:.1%} above what it owes customers; next month {h['low'][-1]:.1%} to {h['high'][-1]:.1%}, 9 times in 10")
        if f := h["flag"]:
            who = "many brokers fell that month" if f["many_brokers"] else "other brokers did not fall that month"
            lines.append(f"  flagged {f['month']}: {f['before']:.1%} to {f['after']:.1%}; {who}; {f['cause']}")
    a, d = study["ranges"]["all"], study["drops"]
    lines += ["", f"Tested on {a['forecasts']:,} later forecasts: {a['segpeer']['inside_90']:.0%} fell inside the 90% range.",
              f"Range penalty (lower is better): {a['segpeer']['penalty']:.2f}, against {a['last month plus or minus']['penalty']:.2f} for last month plus or minus a fixed margin.",
              f"Flagged falls still down after three months: {d['segpeer']['stayed_down']:.0%}, against {d['largest percentage falls']['stayed_down']:.0%} for the largest percentage falls."]
    return "\n".join(lines)


def run_demo(folder: Path) -> int:
    try:
        shown = json.loads((folder / "examples" / "histories.json").read_text())
        study = json.loads((folder / "study" / "results.json").read_text())
    except FileNotFoundError as error:
        print(f"Run the demo from the project folder. Missing: {error.filename}", file=sys.stderr)
        return 2
    print(text(shown, study))
    page = files("segpeer").joinpath("page.html").read_text()
    data = json.dumps({"shown": shown, "study": study}, separators=(",", ":")).replace("<", "\\u003c")
    out = folder / "demo" / "index.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page.replace("__DATA__", data))
    print("Wrote demo/index.html")
    return 0
