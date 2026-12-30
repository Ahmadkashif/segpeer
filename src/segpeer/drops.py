"""Flags unusual falls in a cushion and says whether peers fell too."""
from dataclasses import dataclass

import numpy as np

RARE = 0.02        # a fall this deep was seen in at most 2 of 100 earlier forecasts
MIN_FALL = 0.10    # and it is at least a tenth under both last month and the usual level
PEERS_FELL = 0.40  # "many brokers" when this share of the others were below their middle half


def usual_level(x: np.ndarray, i: int, t: int) -> float:
    """The broker's middle cushion over the year before month t."""
    past = x[i, max(0, t - 12):t]
    return float(np.expm1(np.median(past[np.isfinite(past)])))


@dataclass(frozen=True)
class Drop:
    firm: int
    month: int
    before: float   # cushion as a share of the requirement
    after: float
    usual: float    # middle of the year before
    chance: float
    peers_low: float
    broad: bool
    cause: str


def find_drops(x: np.ndarray, forecast: dict, held: np.ndarray, required: np.ndarray, first: int = 0, last: int | None = None) -> list[Drop]:
    drops = []
    for t in range(max(first, 1), last if last is not None else x.shape[1]):
        chance = forecast["chance"][:, t]
        for i in np.flatnonzero(chance <= RARE):
            before, after = np.expm1(x[i, t - 1]), np.expm1(x[i, t])
            if after > min(before, usual_level(x, i, t)) * (1 - MIN_FALL):  # coming back from a one-month spike is not a fall
                continue
            others = np.delete(chance, i)
            others = others[np.isfinite(others)]
            low = float((others <= 0.25).mean()) if len(others) else 0.0
            grew, shrank = np.log(required[i, t] / required[i, t - 1]), np.log(held[i, t] / held[i, t - 1])
            # The cushion fell by grew - shrank. Say which side did more of it.
            cause = "customer money owed went up" if grew > -shrank else "funds held went down"
            drops.append(Drop(int(i), t, float(before), float(after), usual_level(x, i, t), float(chance[i]), low, low >= PEERS_FELL, cause))
    return drops
