"""Next month's cushion as a range, using only earlier months.

Middle: last month's cushion, pulled part of the way to the firm's own usual level.
Width: the firm's own typical monthly move, pulled towards that of its peers when its history is short.
Shape: how far off earlier forecasts were, in units of that width, over all firms.
"""
import numpy as np

LEVELS = np.array([0.05, 0.25, 0.5, 0.75, 0.95])
MIN_HISTORY = 6      # months of data before a firm gets a forecast
PULL = 0.2           # share of the gap to the usual level closed in a month; chosen on 2016 to 2018
MEMORY = 6           # half-life in months of "usual level"; chosen on 2016 to 2018
WIDTH_MEMORY = 12    # half-life in months of "usual move"
PEER_WEIGHT = 6      # how many months of its own a firm needs to count as much as its peers
MIN_ERRORS = 150     # past forecast errors needed before a range is given


def weighted_mean(x: np.ndarray, half_life: float) -> np.ndarray:
    """Mean of each row, recent months counting more. Gaps are skipped."""
    age = np.arange(x.shape[1])[::-1]
    w = np.where(np.isfinite(x), 0.5 ** (age / half_life), 0.0)
    total = w.sum(axis=1)
    return np.where(total > 0, (w * np.nan_to_num(x)).sum(axis=1) / np.where(total > 0, total, 1), np.nan)


def usual_move(past: np.ndarray, memory: float = WIDTH_MEMORY, peer_weight: float = PEER_WEIGHT) -> np.ndarray:
    """Typical size of a firm's monthly move, shrunk towards the peer median. One freak month is capped."""
    moves = np.abs(np.diff(past, axis=1))
    peers = np.nanmedian(moves) if np.isfinite(moves).any() else np.nan
    if not np.isfinite(peers):
        return np.full(len(past), np.nan)
    own_middle = np.array([np.median(m[np.isfinite(m)]) if np.isfinite(m).any() else peers for m in moves])
    capped = np.minimum(moves, 5 * np.maximum(own_middle, peers / 4)[:, None])
    count = np.isfinite(moves).sum(axis=1)
    own = np.nan_to_num(weighted_mean(capped, memory), nan=peers)
    return np.maximum((count * own + peer_weight * peers) / (count + peer_weight), 1e-4)


def middle_and_width(x: np.ndarray, t: int, pull: float = PULL, memory: float = MEMORY) -> tuple[np.ndarray, np.ndarray]:
    """Forecast for column t from the columns before it."""
    past = x[:, :t]
    last = past[:, -1] if t else np.full(len(x), np.nan)
    enough = np.isfinite(past).sum(axis=1) >= MIN_HISTORY
    if not (enough & np.isfinite(last)).any():
        return np.full(len(x), np.nan), np.full(len(x), np.nan)
    middle = last + pull * (weighted_mean(past, memory) - last)
    return np.where(enough, middle, np.nan), np.where(enough, usual_move(past), np.nan)


def walk(x: np.ndarray, pull: float = PULL, memory: float = MEMORY, own_width: bool = True) -> dict[str, np.ndarray]:
    """Forecast every month in turn, one extra month past the end included.

    Returns the ranges (firms x months+1 x levels) and each month's miss in units of width.
    """
    firms, months = x.shape
    ranges, miss = np.full((firms, months + 1, len(LEVELS)), np.nan), np.full((firms, months), np.nan)
    middles, widths = np.full((firms, months + 1), np.nan), np.full((firms, months + 1), np.nan)
    chance = np.full((firms, months), np.nan)
    for t in range(1, months + 1):
        middle, width = middle_and_width(x, t, pull, memory)
        if not own_width:
            width = np.where(np.isfinite(middle), 1.0, np.nan)
        middles[:, t], widths[:, t] = middle, width
        seen = miss[:, :t][np.isfinite(miss[:, :t])]
        if len(seen) >= MIN_ERRORS:
            ranges[:, t] = middle[:, None] + width[:, None] * np.quantile(seen, LEVELS)
        if t < months:
            miss[:, t] = (x[:, t] - middle) / width
            if len(seen) >= MIN_ERRORS:  # share of earlier misses at least this low
                got = (np.searchsorted(np.sort(seen), miss[:, t], side="right") + 1) / (len(seen) + 1)
                chance[:, t] = np.where(np.isfinite(miss[:, t]), got, np.nan)
    return {"range": ranges, "miss": miss, "middle": middles, "width": widths, "chance": chance}


def own_history(x: np.ndarray, window: int = 24) -> np.ndarray:
    """Baseline: the spread of the firm's own cushion over the last two years."""
    firms, months = x.shape
    out = np.full((firms, months + 1, len(LEVELS)), np.nan)
    for t in range(1, months + 1):
        past = x[:, max(0, t - window):t]
        for i in np.flatnonzero((np.isfinite(x[:, :t]).sum(axis=1) >= MIN_HISTORY) & np.isfinite(x[:, t - 1])):
            out[i, t] = np.quantile(past[i][np.isfinite(past[i])], LEVELS)
    return out


def pinball(actual: np.ndarray, ranges: np.ndarray) -> np.ndarray:
    """Penalty per level. Lower is better."""
    gap = actual[..., None] - ranges
    return np.where(gap >= 0, LEVELS * gap, (LEVELS - 1) * gap)
