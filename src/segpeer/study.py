"""Replays past months: are the ranges honest, and do the flagged falls last?"""
from itertools import islice

import numpy as np

from .drops import MIN_FALL, find_drops, usual_level
from .forecast import own_history, pinball, walk
from .panel import Panel, month_name
from .sheets import CLASSES

TEST_FROM = 2019 * 12   # settings were chosen on the months before this
STAY = 3                # months after a flag when we look again


def forecasts(panel: Panel) -> dict[str, dict]:
    return {c: walk(panel.cushion(c)) for c in CLASSES}


def score(panel: Panel, made: dict[str, dict], first: int = TEST_FROM) -> dict:
    out = {}
    pooled: dict[str, list] = {}
    for c in CLASSES:
        x = panel.cushion(c)
        months = x.shape[1]
        methods = {"segpeer": made[c]["range"], "last month plus or minus": walk(x, pull=0, own_width=False)["range"], "own last two years": own_history(x)}
        methods = {k: v[:, :months] for k, v in methods.items()}
        fair = np.isfinite(x) & np.all([np.isfinite(v).all(axis=-1) for v in methods.values()], axis=0)
        fair[:, :max(0, first - panel.start)] = False
        rows = {}
        for name, ranges in methods.items():
            part = (x[fair], ranges[fair])
            pooled.setdefault(name, []).append(part)
            rows[name] = measure(*part)
        out[c] = {"forecasts": int(fair.sum())} | rows
    out["all"] = {"forecasts": sum(out[c]["forecasts"] for c in CLASSES)} | {
        k: measure(np.concatenate([a for a, _ in v]), np.concatenate([b for _, b in v])) for k, v in pooled.items()}
    return out


def measure(actual: np.ndarray, ranges: np.ndarray) -> dict:
    if not len(actual):
        return {}
    penalty = pinball(actual, ranges)
    return {"penalty": round(float(penalty.mean()) * 100, 4), "low_end_penalty": round(float(penalty[:, 0].mean()) * 100, 4),
            "inside_90": round(float(((actual >= ranges[:, 0]) & (actual <= ranges[:, -1])).mean()), 4),
            "below_low_end": round(float((actual < ranges[:, 0]).mean()), 4)}


def stayed_down(x: np.ndarray, i: int, t: int) -> bool | None:
    """Did it fall below its usual level, and is it still closer to the low than to that level three months on? None if we cannot tell."""
    if t + STAY >= x.shape[1] or not np.isfinite(x[i, t + STAY]):
        return None
    after, later = np.expm1(x[i, [t, t + STAY]])
    usual = usual_level(x, i, t)
    return bool(after < usual and later < (usual + after) / 2)


def drop_test(panel: Panel, made: dict[str, dict], first: int = TEST_FROM) -> dict:
    """Flagged falls against the same number of largest percentage falls."""
    ours, simple, screened, broad, checked = [], [], [], 0, 0
    for c in CLASSES:
        x, d = panel.cushion(c), panel.data[c]
        start = max(1, first - panel.start)
        found = find_drops(x, made[c], d["held"], d["required"], start)
        broad += sum(f.broad for f in found)
        checked += int(np.isfinite(made[c]["chance"][:, start:]).sum())
        ours += [stayed_down(x, f.firm, f.month) for f in found]
        spare = np.expm1(x)
        with np.errstate(all="ignore"):
            fall = np.where(np.isfinite(made[c]["chance"][:, start:]), spare[:, start:] / spare[:, start - 1:-1], np.nan)
        ranked = [(int(k // fall.shape[1]), int(k % fall.shape[1]) + start) for k in np.argsort(fall, axis=None) if np.isfinite(fall.flat[k])]
        simple += [stayed_down(x, i, t) for i, t in ranked[:len(found)]]
        real = (p for p in ranked if spare[p] < usual_level(x, *p) * (1 - MIN_FALL))
        screened += [stayed_down(x, *p) for p in islice(real, len(found))]

    def share(marks):
        known = [m for m in marks if m is not None]
        return {"flags": len(marks), "could_check": len(known), "stayed_down": round(sum(known) / max(len(known), 1), 4)}
    return {"firm_months": checked, "with_many_brokers_falling": broad, "segpeer": share(ours), "largest percentage falls": share(simple),
            "largest falls, spikes left out": share(screened)}


def below_target(panel: Panel, first: int = TEST_FROM) -> dict:
    """How often a month-end report shows a firm under its own target, or under the legal minimum."""
    out = {}
    for c in CLASSES:
        x, goal = panel.cushion(c)[:, max(0, first - panel.start):], panel.target(c)[:, max(0, first - panel.start):]
        with np.errstate(invalid="ignore"):
            out[c] = {"reports": int(np.isfinite(goal).sum()), "below_target": int((x < goal).sum()), "below_minimum": int((x < 0).sum())}
    return out


def latest(panel: Panel, made: dict[str, dict], kind: str) -> list[dict]:
    """The newest month, thinnest cushion first."""
    x, goal, d = panel.cushion(kind), panel.target(kind), panel.data[kind]
    t = x.shape[1] - 1
    rows = []
    for i in np.flatnonzero(np.isfinite(x[:, t])):
        r = made[kind]["range"][i, t + 1]
        rows.append({"firm": panel.firms[i], "cushion": float(np.expm1(x[i, t])), "required": float(d["required"][i, t]),
                     "target": float(np.expm1(goal[i, t])) if np.isfinite(goal[i, t]) else None,
                     "low": float(np.expm1(r[0])) if np.isfinite(r[0]) else None, "high": float(np.expm1(r[-1])) if np.isfinite(r[-1]) else None})
    return sorted(rows, key=lambda r: r["cushion"])


def run(panel: Panel) -> dict:
    made = forecasts(panel)
    return {"months": [month_name(panel.start), month_name(panel.start + panel.months - 1)], "test_from": month_name(max(TEST_FROM, panel.start)),
            "firms": len(panel.firms), "skipped": panel.skipped, "ranges": score(panel, made), "drops": drop_test(panel, made),
            "month_end_reports": below_target(panel)}


def examples(panel: Panel, made: dict[str, dict]) -> dict:
    """Four histories picked by a fixed rule from US futures money, and the newest month without names."""
    kind = "futures"
    x, d = panel.cushion(kind), panel.data[kind]
    t = panel.months - 1
    big = np.isfinite(x[:, max(0, t - 59):]).all(axis=1) & (d["required"][:, t] >= 1e8)
    found = [f for f in find_drops(x, made[kind], d["held"], d["required"], max(1, t - 48), t - 11) if big[f.firm]]
    picks, used = [], set()

    def add(label, i, month=None):
        if i in used:
            return
        used.add(i)
        span = range(t - 59, t + 1)
        r = made[kind]["range"]
        picks.append({"label": label, "firm": panel.firms[i], "months": [month_name(panel.start + s) for s in span],
                      "cushion": [round(float(np.expm1(x[i, s])), 5) for s in span],
                      "low": [number(np.expm1(r[i, s, 0])) for s in [*span, t + 1]], "high": [number(np.expm1(r[i, s, -1])) for s in [*span, t + 1]],
                      "target": number(np.expm1(panel.target(kind)[i, t])), "flag": None if month is None else describe(panel, month)})
    order = np.argsort(np.where(big, d["required"][:, t], 0))[::-1]
    add("largest broker", int(order[0]))
    alone = sorted((f for f in found if not f.broad), key=lambda f: f.after / f.usual)
    for want, label in ((True, "fell and stayed down"), (False, "fell and came back")):
        for f in alone:
            if f.firm not in used and stayed_down(x, f.firm, f.month) is want:
                add(label, f.firm, f)
                break
    steady = np.where(big, np.std(np.nan_to_num(x[:, t - 59:]), axis=1), np.inf)
    for i in np.argsort(steady):
        if i not in used:
            add("steadiest", int(i))
            break
    return {"month": month_name(panel.start + t), "histories": picks,
            "all_cushions": sorted(round(r["cushion"], 4) for r in latest(panel, made, kind))}


def describe(panel: Panel, f) -> dict:
    return {"month": month_name(panel.start + f.month), "before": round(f.before, 5), "after": round(f.after, 5), "usual": round(f.usual, 5),
            "chance": round(f.chance, 4), "peers_low": round(f.peers_low, 3), "many_brokers": f.broad, "cause": f.cause}


def number(v) -> float | None:
    return round(float(v), 5) if np.isfinite(v) else None
