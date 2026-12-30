"""Download the CFTC's monthly broker reports (Excel files), one at a time with a pause. Safe to run again."""
import argparse
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

SITE = "https://www.cftc.gov"
PAGES = ["/MarketReports/financialfcmdata/index.htm", "/MarketReports/financialfcmdata/HistoricalFCMReports/index.htm"]


def get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "public-data-fetch"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read()


def main() -> None:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out", type=Path, default=Path("data/reports"))
    args.add_argument("--pause", type=float, default=1.0)
    options = args.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    links: dict[str, None] = {}
    for page in PAGES:
        text = get(SITE + page).decode("utf-8", "replace")
        links |= dict.fromkeys(re.findall(r'href="((?:https://www\.cftc\.gov)?/[^"]+\.xlsx?)"', text, re.I))
    # Reports before 2011 do not give the money held, only the money owed.
    old = re.compile(r"tmfcmdata|fcmdata\d\d(0\d|10)")
    links = {link: None for link in links if not old.search(link)}
    print(len(links), "files to have")
    for link in links:
        path = urllib.parse.unquote(link.replace(SITE, ""))
        target = options.out / re.sub(r"[^A-Za-z0-9.]+", "-", path.strip("/"))[-90:]
        if target.exists():
            continue
        try:
            body = get(SITE + urllib.parse.quote(path, safe="/@"))
        except OSError as error:
            print("missed", path, error, file=sys.stderr)
        else:
            if body[:2] in (b"PK", b"\xd0\xcf"):
                target.write_bytes(body)
                print(target.name, len(body))
            else:
                print("not an Excel file", path, file=sys.stderr)
        time.sleep(options.pause)


if __name__ == "__main__":
    main()
