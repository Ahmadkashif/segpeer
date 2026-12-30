import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from segpeer import cli
from segpeer.drops import find_drops
from segpeer.forecast import LEVELS, own_history, pinball, walk
from segpeer.panel import build, firm_key, month_index, month_name
from segpeer.sheets import as_date, columns, money, read_report
from segpeer.study import TEST_FROM, measure, run, stayed_down

ROOT = Path(__file__).resolve().parents[1]


def record(firm, month, held, required, **more):
    return {"firm": firm, "asof": f"{month_name(month)}-28", "futures_held": held, "futures_required": required,
            "futures_excess": held - required, "futures_target": 1e6} | more


def made_up(firms=30, months=60, noise=0.05, seed=0, start=TEST_FROM - 30):
    """Brokers whose log cushion wanders around their own level."""
    rng = np.random.default_rng(seed)
    records = []
    for f in range(firms):
        level, now = 0.05 + 0.2 * rng.random(), None
        size = noise * (0.2 + rng.random())
        now = level
        for t in range(months):
            now = max(now + 0.3 * (level - now) + size * rng.normal() * 0.2, 0.005)
            records.append(record(f"BROKER {f:02d} LLC", start + t, 1e8 * np.exp(now), 1e8))
    return records


def write_xlsx(path, rows):
    """A tiny workbook with inline text, enough for the reader."""
    body = ""
    for n, row in enumerate(rows, 1):
        body += f'<row r="{n}">' + "".join(
            f'<c r="{chr(65 + i)}{n}"><v>{v}</v></c>' if isinstance(v, (int, float)) else f'<c r="{chr(65 + i)}{n}" t="inlineStr"><is><t>{v}</t></is></c>'
            for i, v in enumerate(row) if v is not None) + "</row>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>')


# 1. Reading the files
def test_reads_a_file_with_titles_split_over_rows(tmp_path):
    write_xlsx(tmp_path / "a.xlsx", [
        [None, "Futures Commission Merchant", "As of", "Customers' Assets", "Customers' Seg", "Excess/Deficient"],
        [None, None, "Date", "in Seg", "Required 4d(a)(2)", "Funds in Seg"],
        [None, "(a)", None, "(e)", "(f)", "(g)"],
        [1, "ALPHA LLC", 46326, 110, 100, 10],
        [None, "TOTAL", None, 110, 100, 10],
        [None, "(g): Excess funds are ..."]])
    assert read_report(tmp_path / "a.xlsx") == [{"firm": "ALPHA LLC", "asof": "2026-10-31", "futures_held": 110.0, "futures_required": 100.0, "futures_excess": 10.0}]


def test_customer_classes_are_not_mixed_up():
    titles = {"A": "Futures Commission Merchant", "B": "As of Date", "C": "Target Residual Interest in Seg", "D": "Target Residual Interest in Section 30.7",
              "E": "Target Residual Interest in Cleared Swap Seg", "F": "Excess/Deficient Funds in Cleared Swap Seg Accounts", "G": "Customer Amount Pt. 30 Required",
              "H": "Excess Net Capital", "I": "Net Capital Requirement"}
    found, _ = columns([titles, {"A": "X", "B": "46326"}])
    assert (found["futures_target"], found["foreign_target"], found["swaps_target"], found["swaps_excess"], found["foreign_required"], found["capital_excess"],
            found["capital_required"]) == ("C", "D", "E", "F", "G", "H", "I")


def test_values():
    assert money("(1,250)") == -1250 and money("-") == 0 and money("n/a") is None and money(None) is None
    assert as_date("46326").isoformat() == "2026-10-31" and as_date("1/31/2015").isoformat() == "2015-01-31" and as_date("12345678") is None


def test_figures_that_do_not_add_up_are_dropped_and_counted():
    good, bad = record("A", 24200, 1.2e8, 1e8), record("B", 24200, 1.2e8, 1e8, futures_excess=9e7)
    panel = build([good, bad])
    assert panel.skipped["numbers do not add up"] == 1
    assert np.isfinite(panel.cushion("futures")).sum() == 1


# 2. Names
def test_spellings_of_one_broker_are_joined():
    assert firm_key("J.P. MORGAN SECURITIES, LLC") == firm_key("JP Morgan Securities LLC")
    assert firm_key("R.J. O'BRIEN & ASSOCIATES, INC.") == firm_key("RJ OBRIEN AND ASSOCIATES LLC")
    assert firm_key("UBS SECURITIES LLC") != firm_key("UBS FINANCIAL SERVICES INC")


# 3. No peeking
def test_later_months_never_change_a_forecast():
    x = build(made_up()).cushion("futures")
    changed = x.copy()
    changed[:, 40:] = 9.0
    a, b = walk(x), walk(changed)
    np.testing.assert_array_equal(a["range"][:, :41], b["range"][:, :41])
    np.testing.assert_array_equal(own_history(x)[:, :41], own_history(changed)[:, :41])


# 4. Honest ranges
def test_ranges_hold_their_share_and_beat_a_fixed_margin():
    x = build(made_up(firms=60, months=80)).cushion("futures")
    ours, plain = walk(x)["range"][:, :-1], walk(x, 0, own_width=False)["range"][:, :-1]
    ok = np.isfinite(ours).all(-1) & np.isfinite(plain).all(-1)
    assert 0.86 < measure(x[ok], ours[ok])["inside_90"] < 0.94
    assert measure(x[ok], ours[ok])["penalty"] < measure(x[ok], plain[ok])["penalty"]


def test_pinball_by_hand():
    got = pinball(np.array([1.0]), np.zeros((1, 5)))
    np.testing.assert_allclose(got[0], LEVELS)
    np.testing.assert_allclose(pinball(np.array([-1.0]), np.zeros((1, 5)))[0], 1 - LEVELS)


def test_a_gap_or_new_broker_gets_no_range():
    records = made_up() + [record("NEWCOMER", TEST_FROM + 29, 2e8, 1e8)]
    panel = build(records)
    i = panel.firms.index("NEWCOMER")
    assert np.isnan(walk(panel.cushion("futures"))["range"][i]).all()


# 5 and 6. Flags
def flags(records, month):
    panel = build(records)
    x, d = panel.cushion("futures"), panel.data["futures"]
    return [(panel.firms[f.firm], f) for f in find_drops(x, walk(x), d["held"], d["required"], month, month + 1)]


def shock(records, month, firms, held=1.0, required=1.0):
    out = []
    for r in records:
        if r["asof"].startswith(month_name(TEST_FROM - 30 + month)) and int(r["firm"][7:9]) in firms:
            h, q = r["futures_held"] * held, r["futures_required"] * required
            r = r | {"futures_held": h, "futures_required": q, "futures_excess": h - q}
        out.append(r)
    return out


def test_a_sudden_fall_is_flagged_with_its_side():
    base = made_up()
    level = build(base).cushion("futures")[3, 50]
    found = dict(flags(shock(base, 50, {3}, held=float(np.exp(-0.9 * level))), 50))
    assert not found["BROKER 03 LLC"].broad and found["BROKER 03 LLC"].cause == "funds held went down"
    found = dict(flags(shock(base, 50, {3}, required=float(np.exp(0.9 * level))), 50))
    assert found["BROKER 03 LLC"].cause == "customer money owed went up"


def test_when_most_brokers_fall_the_flag_says_so():
    found = dict(flags(shock(made_up(), 50, set(range(25)), held=0.96), 50))
    assert found and all(f.broad for f in found.values())


def test_a_broker_that_always_swings_is_not_flagged_for_a_swing():
    base = made_up()
    rows = [record("SWINGER", TEST_FROM - 30 + t, 1e8 * (1.5 if t % 2 else 1.2), 1e8) for t in range(51)]
    assert rows[50]["futures_held"] == 1.2e8 and rows[49]["futures_held"] == 1.5e8
    assert "SWINGER" not in dict(flags(base + rows, 50))
    calm = [record("CALM", TEST_FROM - 30 + t, 1e8 * (1.2 if t == 50 else 1.5), 1e8) for t in range(51)]
    assert "CALM" in dict(flags(base + calm, 50))


# 7. Did it last
def test_stayed_down():
    x = np.log1p(np.array([[0.10, 0.04, 0.05, 0.05, 0.05], [0.10, 0.04, 0.05, 0.05, 0.09], [0.10, 0.04, 0.05, 0.05, np.nan]]))
    assert [stayed_down(x, i, 1) for i in range(3)] == [True, False, None]
    assert stayed_down(x, 0, 3) is None


def test_coming_back_from_a_spike_is_not_a_fall():
    base = made_up()
    spike = [record("SPIKE", TEST_FROM - 30 + t, 1e8 * (1.5 if t == 49 else 1.1), 1e8) for t in range(54)]
    assert "SPIKE" not in dict(flags(base + spike, 50))
    x = np.log1p(np.array([[0.05] * 6 + [0.5] + [0.05] * 5]))
    assert stayed_down(x, 0, 7) is False


def test_the_study_runs_and_scores_the_same_months_for_all_methods():
    result = run(build(made_up(firms=40, months=70)))
    row = result["ranges"]["futures"]
    assert row["forecasts"] > 500 and {"segpeer", "last month plus or minus", "own last two years"} < set(row)
    assert result["drops"]["segpeer"]["flags"] == result["drops"]["largest percentage falls"]["flags"]


# Demo and command line
def test_demo_is_offline_and_self_contained(tmp_path, monkeypatch, capsys):
    for name in ("examples", "study"):
        (tmp_path / name).symlink_to(ROOT / name)
    monkeypatch.chdir(tmp_path)
    assert cli.main(["demo"]) == 0
    page = (tmp_path / "demo" / "index.html").read_text()
    assert "__DATA__" not in page and "<link" not in page and "src=" not in page
    shown = json.loads((ROOT / "examples" / "histories.json").read_text())
    printed = capsys.readouterr().out
    assert len(shown["histories"]) == 4 and all(h["firm"] in printed for h in shown["histories"])


def test_missing_files_give_a_plain_message(tmp_path, monkeypatch, capsys):
    assert cli.main(["--data", str(tmp_path), "latest"]) == 2 and "fetch_reports.py" in capsys.readouterr().err
    monkeypatch.chdir(tmp_path)
    assert cli.main(["demo"]) == 2


def test_month_numbers_round_trip():
    assert month_name(month_index("2026-01-31")) == "2026-01" and month_name(month_index("2025-12-31")) == "2025-12"
