"""Reads the CFTC's monthly Excel files: .xlsx with the standard library, older .xls with xlrd."""
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
CLASSES = {"futures": "US futures", "foreign": "Foreign futures", "swaps": "Cleared swaps"}

# Column titles changed over the years, so match on words. The first rule that fits wins.
TITLES = [
    ("firm", r"futures commission merchant|name of fcm|^fcm$"),
    ("asof", r"as of|a/o"),
    ("swaps_target", r"target.*swap"), ("foreign_target", r"target.*30\.?7|target.*(part|pt).? 30"), ("futures_target", r"target.*seg"),
    ("swaps_excess", r"(excess|deficien).*swap"), ("foreign_excess", r"(excess|deficien).*30\.?7|(excess|deficien).*(part|pt).? 30"),
    ("capital_excess", r"excess net capital"), ("futures_excess", r"(excess|deficien).*seg"),
    ("swaps_required", r"swap.*requir"), ("foreign_required", r"(part|pt).? 30.*(requir|secured)|30\.7.*requir"), ("futures_required", r"seg.*requir|requir.*seg"),
    ("swaps_held", r"funds in.*swap"), ("foreign_held", r"funds in.*30\.?7"), ("futures_held", r"assets in seg"),
    ("capital", r"adjusted net capital"), ("capital_required", r"net capital requir"),
]


def cells(path: Path) -> list[list[dict[str, str]]]:
    """Every sheet as a list of rows, each row a dict of column to text."""
    if path.suffix.lower() == ".xls":
        import xlrd
        book = xlrd.open_workbook(path)
        return [[{str(c): " ".join(str(v).split()) for c, v in enumerate(sheet.row_values(r)) if str(v).strip()} for r in range(sheet.nrows)]
                for sheet in book.sheets()]
    with zipfile.ZipFile(path) as book:
        names = book.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = ["".join(t.text or "" for t in s.iter(NS + "t")) for s in ET.fromstring(book.read("xl/sharedStrings.xml"))]
        sheets = []
        for name in sorted(n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)):
            rows = []
            for row in ET.fromstring(book.read(name)).iter(NS + "row"):
                out = {}
                for c in row:
                    value = c.find(NS + "v")
                    text = shared[int(value.text)] if c.get("t") == "s" and value is not None else \
                        value.text if value is not None else "".join(t.text or "" for t in c.iter(NS + "t"))
                    if text and text.strip():
                        out[re.sub(r"\d", "", c.get("r", ""))] = " ".join(text.split())
                rows.append(out)
            sheets.append(rows)
    return sheets


def columns(rows: list[dict[str, str]]) -> tuple[dict[str, str], int]:
    """Which column holds what, and where the table starts. Titles may be split over several rows."""
    start = next((i for i, r in enumerate(rows) if any(re.search("commission merchant", v, re.I) for v in r.values())), None)
    if start is None:
        return {}, 0
    first = next((i for i in range(start + 1, len(rows)) if is_date(rows[i])), len(rows))
    titles: dict[str, str] = {}
    for row in rows[max(0, start - 3):first]:
        for column, text in row.items():
            titles[column] = (titles.get(column, "") + " " + text).strip().lower()
    found: dict[str, str] = {}
    for column, text in titles.items():
        name = next((n for n, rule in TITLES if re.search(rule, text)), None)
        if name and name not in found:
            found[name] = column
    return found, first


def is_date(row: dict[str, str]) -> bool:
    return any(as_date(v) for v in row.values())


def as_date(text: str) -> date | None:
    """An Excel day number or m/d/yyyy, between 2002 and 2040."""
    if re.fullmatch(r"\d{5}(\.0+)?", text) and 37257 <= float(text) <= 51500:
        return date(1899, 12, 30) + timedelta(days=int(float(text)))
    if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text):
        return date(int(m[3]), int(m[1]), int(m[2]))
    return None


def money(text: str | None) -> float | None:
    if text is None:
        return None
    text = text.replace(",", "").replace("$", "").strip()
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return float(text)
    except ValueError:
        return 0.0 if text in {"-", "--"} else None


def read_report(path: Path) -> list[dict]:
    """One record per firm: name, month end and the money columns that the file has."""
    records = []
    for rows in cells(path):
        found, first = columns(rows)
        if "firm" not in found or "asof" not in found:
            continue
        for row in rows[first:]:
            day = as_date(row.get(found["asof"], ""))
            name = row.get(found["firm"], "")
            if day and name:
                records.append({"firm": name, "asof": day.isoformat()}
                               | {k: money(row.get(c)) for k, c in found.items() if k not in ("firm", "asof")})
    return records
