"""Krippendorff's alpha (nominal, ordinal, interval), as used for every agreement figure in the paper."""
import itertools

import numpy as np


def kripp_alpha(units, metric="interval"):
    """Krippendorff's alpha. units: list of lists of values (one list per unit, >=2 values)."""
    units = [u for u in units if len(u) >= 2]
    vals = sorted({v for u in units for v in u})
    idx = {v: i for i, v in enumerate(vals)}
    k = len(vals)
    o = np.zeros((k, k))
    for u in units:
        m = len(u)
        for i, j in itertools.permutations(range(m), 2):
            o[idx[u[i]], idx[u[j]]] += 1 / (m - 1)
    nc = o.sum(1)
    n = nc.sum()
    if metric == "interval":
        d = np.array([[(a - b) ** 2 for b in vals] for a in vals], float)
    elif metric == "ordinal":
        d = np.zeros((k, k))
        for a in range(k):
            for b in range(k):
                lo, hi = min(a, b), max(a, b)
                d[a, b] = (nc[lo:hi + 1].sum() - (nc[lo] + nc[hi]) / 2) ** 2
    else:
        d = 1 - np.eye(k)
    Do = (o * d).sum() / n
    De = (np.outer(nc, nc) * d).sum() / (n * (n - 1))
    return 1 - Do / De
