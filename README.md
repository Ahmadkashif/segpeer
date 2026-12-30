# segpeer

Futures brokers in the US must keep customers' money apart from their own and add some of their own as a cushion. The regulator publishes each broker's totals every month, but as separate spreadsheets that do not show which cushions are thin or falling.

segpeer joins the spreadsheets, gives a range for each broker's next month and flags falls that are unusual for that broker.

![Demo page: cushions of all brokers, one broker's history and the measured results](demo/screenshot.png)

## Quick start

```sh
uv run segpeer demo            # offline, writes demo/index.html
```

To use the full history, download the reports once (about 6 minutes, one small file at a time):

```sh
uv run python scripts/fetch_reports.py
uv run segpeer latest                     # newest month, thinnest cushion first
uv run segpeer firm "stonex"
uv run segpeer drops --months 6
```

## How it works

1. **Cushion.** Money held for customers, divided by money owed to them, minus one. Brokers owing under $1 million are left out. US futures, foreign futures and cleared swaps are tracked apart.
2. **Middle of the range.** Last month's cushion, moved a fifth of the way back to the broker's own usual level.
3. **Width of the range.** The broker's own typical monthly move. A broker with a short history borrows from its peers.
4. **Shape of the range.** How far off all earlier forecasts were. No bell curve is assumed.
5. **Flags.** A fall is flagged when at most 2 in 100 earlier forecasts missed by that much, and the cushion ends at least a tenth below both last month and the usual level. Each flag says if many brokers fell together, and which side moved: the money owed or the funds held.

These are fixed statistics. No language model is used.

## Measured results

We replayed January 2019 to October 2026 month by month: 8,961 forecasts, each made from earlier months only. The settings were chosen on 2016 to 2018.

**Range for next month**

| Method | Inside the 90% range | Penalty (lower is better) | Penalty at the low end |
|---|---|---|---|
| **segpeer** | 88.5% | 0.94 | 0.43 |
| Last month, plus or minus a fixed margin | 92.5% | 1.12 | 0.77 |
| The broker's own last two years | 69.1% | 1.69 | 0.58 |

The penalty is the average pinball loss times 100, over five points of the range. Most of the gain comes from giving each broker its own width. Moving the middle towards the usual level helps mainly at the low end: without it the penalty is 0.96, and the low end penalty 0.49.

**Flagged falls that lasted three months**

| Method | Flags | Still down |
|---|---|---|
| **segpeer** | 133 | 63% |
| Largest percentage falls | 133 | 43% |
| Largest percentage falls, returns from spikes left out | 133 | 54% |

The last row is the fairest comparison. The gap is modest and rests on about 124 flags for each method.

To run it again: `uv run segpeer study`.

## Limits

- **Month-end only.** The daily figures are not public. A broker can be thin mid-month and look fine in this data.
- **It does not predict shortfalls.** Since 2019, 6 of 9,225 month-end figures were below the broker's own target and 1 below the legal minimum. That is too few to test a warning on.
- **A thin cushion is not a sign of trouble.** Large brokers often run one, and the target is the broker's own choice.
- **Cleared swaps ranges are slightly narrow**: 87% inside, where 90% was the aim.
- **Mergers and new names** start a new history.
- The rule that ignores returns from one-month spikes was added after we saw the first results on the test years.

This is not financial advice and does not rate any broker.

## Data

CFTC financial data for futures commission merchants. The spreadsheets are not in this repo. See [DATA_LICENSES.md](DATA_LICENSES.md).

## Licence

MIT, for the code.
