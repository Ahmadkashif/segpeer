"""Turns monthly records into one table per class: firms down, months across."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .sheets import CLASSES, read_report

FLOOR = 1e6  # below $1 million of customer money, a ratio means little
KEEP = ("held", "required", "excess", "target")


def firm_key(name: str) -> str:
    """The same firm is typed in several ways: "J.P. MORGAN SECURITIES, LLC" and "JP MORGAN SECURITIES LLC"."""
    key = re.sub(r"[.,'()*]", "", name.upper().replace("&", " AND "))
    key = re.sub(r"\b(LLC|INC|LP|LTD|CORP|CORPORATION|INCORPORATED|LIMITED|CO|COMPANY|L L C|THE)\b", " ", key)
    return " ".join(key.split())


def month_index(day: str) -> int:
    return int(day[:4]) * 12 + int(day[5:7]) - 1


def month_name(index: int) -> str:
    return f"{index // 12}-{index % 12 + 1:02d}"


@dataclass
class Panel:
    firms: list[str]          # latest spelling
    start: int                # month index of column 0
    data: dict[str, dict[str, np.ndarray]]  # class -> held/required/excess/target -> firms x months
    listed: np.ndarray        # was the firm in that month's report
    skipped: dict[str, int]

    @property
    def months(self) -> int:
        return self.listed.shape[1]

    def cushion(self, kind: str) -> np.ndarray:
        """log(held / required). Zero means exactly the legal minimum. Missing where there is too little money."""
        d = self.data[kind]
        with np.errstate(all="ignore"):
            ok = (d["required"] >= FLOOR) & (d["held"] > 0)
            return np.where(ok, np.log(np.where(ok, d["held"], 1) / np.where(ok, d["required"], 1)), np.nan)

    def target(self, kind: str) -> np.ndarray:
        """The firm's own target, on the same scale as the cushion. Missing where none is given."""
        d = self.data[kind]
        with np.errstate(all="ignore"):
            return np.where((d["target"] > 0) & (d["required"] >= FLOOR), np.log1p(d["target"] / d["required"]), np.nan)


def build(records: list[dict]) -> Panel:
    if not records:
        raise ValueError("no broker records found")
    records = sorted(records, key=lambda r: r["asof"])
    names = {firm_key(r["firm"]): r["firm"] for r in records}
    where = {k: i for i, k in enumerate(sorted(names))}
    start, stop = month_index(records[0]["asof"]), month_index(records[-1]["asof"]) + 1
    shape = (len(where), stop - start)
    data = {c: {k: np.full(shape, np.nan) for k in KEEP} for c in CLASSES}
    listed, skipped = np.zeros(shape, bool), {"numbers do not add up": 0}
    for r in records:
        i, t = where[firm_key(r["firm"])], month_index(r["asof"]) - start
        listed[i, t] = True
        for c in CLASSES:
            held, required, excess, target = (r.get(f"{c}_{k}") for k in KEEP)
            if held is None or required is None:
                continue
            if excess is not None and abs(held - required - excess) > max(0.02 * abs(held), 1e5):
                skipped["numbers do not add up"] += 1
                continue
            for k, v in zip(KEEP, (held, required, excess, target)):
                data[c][k][i, t] = np.nan if v is None else v
    return Panel([names[k] for k in sorted(names)], start, data, listed, skipped)


def load(folder: Path) -> Panel:
    files = sorted(folder.glob("*.xls*"))
    if not files:
        raise FileNotFoundError(f"no reports in {folder}. Run: uv run python scripts/fetch_reports.py")
    return build([r for f in files for r in read_report(f)])


def save_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1) + "\n")
