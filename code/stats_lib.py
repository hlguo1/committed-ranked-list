#!/usr/bin/env python3
"""Pure Python 3 standard-library statistics for Committing the Ranked List.

Implements:
  - clopper_pearson_ci: exact two-sided binomial CI (via incomplete beta / exact binomial bisection)
  - cohens_kappa: Cohen's kappa (None when undefined, i.e., pe == 1)
  - gwets_ac1: Gwet's AC1 (Q = number of distinct marks used by either coder; 1.0 when Q <= 1)
  - fisher_exact_one_sided: one-sided hypergeometric tail P(X >= a)
  - spearman_rho: Spearman rank correlation with average ranks
  - rank_permutation_pvalue: exact for k <= 8, else 50,000 shuffles (seed=0)
  - binomial_sign_test_one_sided: P(X >= k) under Binomial(n, 0.5)
  - mann_whitney_u_one_sided: one-sided U test (x > y) with tie and continuity correction
  - exact_placement_test: exact placement test over all C(n, m) subsets (e.g. C(16,3)=560)
"""
from __future__ import annotations

import itertools
import math
import random
from collections import Counter
from typing import Sequence


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    lg_n1 = math.lgamma(n + 1)
    total = 0.0
    for i in range(k + 1):
        total += math.exp(lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q)
    return min(1.0, max(0.0, total))


def _binom_sf(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    if k > n:
        return 0.0
    if p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    log_p = math.log(p)
    log_q = math.log(1.0 - p)
    lg_n1 = math.lgamma(n + 1)
    total = 0.0
    for i in range(k, n + 1):
        total += math.exp(lg_n1 - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q)
    return min(1.0, max(0.0, total))


def clopper_pearson_ci(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Exact two-sided (1 - alpha) Clopper-Pearson confidence interval."""
    if n <= 0:
        raise ValueError("n must be positive")
    if k < 0 or k > n:
        raise ValueError("k must satisfy 0 <= k <= n")
    half = alpha / 2.0

    # Lower bound: solve P(X >= k | p) = alpha / 2
    if k == 0:
        lo = 0.0
    else:
        a, b = 0.0, 1.0
        for _ in range(80):
            mid = 0.5 * (a + b)
            if _binom_sf(k, n, mid) < half:
                a = mid
            else:
                b = mid
        lo = 0.5 * (a + b)

    # Upper bound: solve P(X <= k | p) = alpha / 2
    if k == n:
        hi = 1.0
    else:
        a, b = 0.0, 1.0
        for _ in range(80):
            mid = 0.5 * (a + b)
            if _binom_cdf(k, n, mid) > half:
                a = mid
            else:
                b = mid
        hi = 0.5 * (a + b)

    return lo, hi


def cohens_kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Cohen's kappa; returns None if expected agreement pe == 1."""
    if len(a) != len(b) or not a:
        raise ValueError("Inputs must be non-empty sequences of equal length")
    n = len(a)
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca = Counter(a)
    cb = Counter(b)
    cats = set(ca) | set(cb)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    if pe >= 1.0 - 1e-15:
        return None
    return (po - pe) / (1.0 - pe)


def gwets_ac1(a: Sequence[str], b: Sequence[str]) -> float:
    """Gwet's AC1 where Q is the number of distinct marks used by either coder.

    Returns 1.0 by convention when both coders give one mark to every item (Q <= 1).
    """
    if len(a) != len(b) or not a:
        raise ValueError("Inputs must be non-empty sequences of equal length")
    n = len(a)
    cats = set(a) | set(b)
    q = len(cats)
    if q <= 1:
        return 1.0
    po = sum(1 for x, y in zip(a, b) if x == y) / n
    ca = Counter(a)
    cb = Counter(b)
    pe = sum(((ca[c] + cb[c]) / (2.0 * n)) * (1.0 - (ca[c] + cb[c]) / (2.0 * n)) for c in cats) / (q - 1)
    if pe >= 1.0 - 1e-15:
        return 1.0 if po >= 1.0 - 1e-15 else 0.0
    return (po - pe) / (1.0 - pe)


def agreement_summary(a: Sequence[str], b: Sequence[str]) -> dict:
    """Raw agreement, Cohen's kappa, Gwet's AC1, and Q."""
    if len(a) != len(b) or not a:
        raise ValueError("Inputs must be non-empty sequences of equal length")
    n = len(a)
    raw = sum(1 for x, y in zip(a, b) if x == y) / n
    q = len(set(a) | set(b))
    return {
        "n": n,
        "raw": raw,
        "raw_count": sum(1 for x, y in zip(a, b) if x == y),
        "kappa": cohens_kappa(a, b),
        "ac1": gwets_ac1(a, b),
        "Q": q,
    }


def _log_comb(n: int, k: int) -> float:
    if k < 0 or k > n:
        return float("-inf")
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher_exact_one_sided(a: int, b: int, c: int, d: int, alternative: str = "greater") -> float:
    """One-sided Fisher exact test (hypergeometric tail) for 2x2 table [[a, b], [c, d]].

    alternative="greater": P(X >= a)
    alternative="less":    P(X <= a)
    """
    r1 = a + b
    r2 = c + d
    c1 = a + c
    n = r1 + r2
    lo = max(0, c1 - r2)
    hi = min(r1, c1)
    log_denom = _log_comb(n, c1)
    if alternative == "greater":
        rng = range(a, hi + 1)
    elif alternative == "less":
        rng = range(lo, a + 1)
    else:
        raise ValueError("alternative must be 'greater' or 'less'")
    total = 0.0
    for x in rng:
        total += math.exp(_log_comb(r1, x) + _log_comb(r2, c1 - x) - log_denom)
    return min(1.0, max(0.0, total))


def _average_ranks(vals: Sequence[float]) -> list[float]:
    n = len(vals)
    indexed = sorted(enumerate(vals), key=lambda t: t[1])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        avg = 0.5 * (i + j) + 1.0
        for k in range(i, j + 1):
            ranks[indexed[k][0]] = avg
        i = j + 1
    return ranks


def spearman_rho(x: Sequence[float], y: Sequence[float]) -> float:
    """Spearman rank correlation with average ranks for ties."""
    if len(x) != len(y) or len(x) < 2:
        raise ValueError("Need equal-length sequences of length >= 2")
    rx = _average_ranks(x)
    ry = _average_ranks(y)
    mx = sum(rx) / len(rx)
    my = sum(ry) / len(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    dx = sum((a - mx) ** 2 for a in rx)
    dy = sum((b - my) ** 2 for b in ry)
    if dx <= 0.0 or dy <= 0.0:
        return float("nan")
    return num / math.sqrt(dx * dy)


def rank_permutation_pvalue(
    x: Sequence[float],
    y: Sequence[float],
    *,
    exact_limit: int = 8,
    n_shuffles: int = 50000,
    seed: int = 0,
) -> tuple[float, float, str]:
    """One-sided permutation p-value for Spearman rho >= observed rho.

    Exact over all k! permutations when len(x) <= exact_limit; otherwise
    Monte Carlo with n_shuffles (seed=0).
    Returns (obs_rho, p_value, mode).
    """
    obs = spearman_rho(x, y)
    k = len(x)
    rx = _average_ranks(x)
    ry = _average_ranks(y)
    mx = sum(rx) / k
    my = sum(ry) / k
    cx = [a - mx for a in rx]
    cy = [b - my for b in ry]
    denom = math.sqrt(sum(a * a for a in cx) * sum(b * b for b in cy))
    if denom <= 0.0:
        return obs, 1.0, "degenerate"
    eps = 1e-12
    if k <= exact_limit:
        total = 0
        ge = 0
        for perm in itertools.permutations(cy):
            r = sum(a * b for a, b in zip(cx, perm)) / denom
            if r >= obs - eps:
                ge += 1
            total += 1
        return obs, ge / total, "exact"
    rng = random.Random(seed)
    cy_copy = list(cy)
    ge = 0
    for _ in range(n_shuffles):
        rng.shuffle(cy_copy)
        r = sum(a * b for a, b in zip(cx, cy_copy)) / denom
        if r >= obs - eps:
            ge += 1
    return obs, (ge + 1) / (n_shuffles + 1), f"mc_{n_shuffles}"


def binomial_sign_test_one_sided(k: int, n: int, p0: float = 0.5) -> float:
    """One-sided binomial sign test P(X >= k | Binomial(n, p0))."""
    return _binom_sf(k, n, p0)


def _norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def mann_whitney_u_one_sided(x: Sequence[float], y: Sequence[float], alternative: str = "greater") -> tuple[float, float]:
    """One-sided Mann-Whitney U test (normal approximation with tie & continuity correction).

    alternative="greater": tests whether x tends to be larger than y.
    alternative="less":    tests whether x tends to be smaller than y.
    Returns (U_x, p_value).
    """
    n1, n2 = len(x), len(y)
    if n1 == 0 or n2 == 0:
        raise ValueError("Empty sample")
    combined = list(x) + list(y)
    ranks = _average_ranks(combined)
    r1 = sum(ranks[:n1])
    u1 = r1 - n1 * (n1 + 1) / 2.0
    n = n1 + n2
    tie_counts = Counter(combined)
    tie_term = sum(t * (t * t - 1) for t in tie_counts.values())
    mu = n1 * n2 / 2.0
    var = (n1 * n2 / 12.0) * (n + 1.0 - tie_term / (n * (n - 1.0))) if n > 1 else 0.0
    if var <= 0.0:
        return u1, 1.0
    sd = math.sqrt(var)
    if alternative == "greater":
        z = (u1 - mu - 0.5) / sd
        return u1, 1.0 - _norm_cdf(z)
    elif alternative == "less":
        z = (u1 - mu + 0.5) / sd
        return u1, _norm_cdf(z)
    else:
        raise ValueError("alternative must be 'greater' or 'less'")


def exact_placement_test(n: int, success_ranks_1based: Sequence[int]) -> dict:
    """Exact rank-order placement test over all C(n, m) subsets of {1..n}.

    Lower rank = predicted better (more stable / higher priority).
    - Top-half count: number of successes with rank <= n // 2 (for even n).
    - Pairwise concordance: probability a uniformly chosen (success, non-success)
      pair has success ranked strictly ahead (smaller rank index) of non-success.
    - Exact p-value: fraction of all C(n, m) placements with rank sum <= observed
      rank sum (equivalently concordance >= observed concordance).
    """
    sr = sorted(success_ranks_1based)
    m = len(sr)
    if m == 0 or m >= n:
        raise ValueError("Need 0 < m < n")
    obs_sum = sum(sr)
    # Number of non-successes ranked after each success s_i:
    # total items after s_i is (n - s_i); successes after s_i is (m - 1 - i)
    obs_concordant = sum((n - s) - (m - 1 - i) for i, s in enumerate(sr))
    total_pairs = m * (n - m)
    concordance = obs_concordant / total_pairs

    total_combos = 0
    le_combos = 0
    for comb in itertools.combinations(range(1, n + 1), m):
        total_combos += 1
        if sum(comb) <= obs_sum:
            le_combos += 1

    half = n // 2
    top_half = sum(1 for s in sr if s <= half)
    return {
        "n": n,
        "m": m,
        "success_ranks": sr,
        "obs_rank_sum": obs_sum,
        "concordance": concordance,
        "obs_concordant_pairs": obs_concordant,
        "total_pairs": total_pairs,
        "top_half_successes": top_half,
        "bottom_half_successes": m - top_half,
        "total_placements": total_combos,
        "placements_le_obs": le_combos,
        "p_exact": le_combos / total_combos,
    }
