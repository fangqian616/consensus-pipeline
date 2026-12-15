"""Decision diagnostics. Keep integers until display, including ties and stress checks."""

from fractions import Fraction
from itertools import combinations
from statistics import median


def leaders(values):
    if not values:
        return []
    best = max(values.values())
    return [o for o, value in values.items() if value == best]


def _comparisons(options, values, total):
    # Twice Borda points: win=2, draw=1. This shares tied ranks equally.
    points = dict.fromkeys(options, 0)
    wins = dict.fromkeys(options, 0)
    pairs = []
    for a, b in combinations(options, 2):
        left = sum(row[a] > row[b] for row in values.values())
        right = sum(row[a] < row[b] for row in values.values())
        ties = len(values) - left - right
        points[a] += 2 * left + ties
        points[b] += 2 * right + ties
        wins[a] += left > right
        wins[b] += left < right
        pairs.append({"a": a, "b": b, "left": left, "right": right, "tied": ties})
    med = {o: median(row[o] for row in values.values()) for o in options}
    return {
        "median": leaders(med),
        "borda": leaders(points),
        "condorcet": [o for o in options if wins[o] == len(options) - 1],
        "median_scores": {o: round(v / total, 3) for o, v in med.items()},
        "borda_points": {o: v / 2 for o, v in points.items()},
        "pairs": pairs,
    }


def _stress(weights, sums, matrix, leader, pct):
    """For each rival the worst gap is sum(d) - t*sum(abs(d)).
    The normalising divisor is common and positive for 0 <= t < 1.
    """
    risks = []
    for rival in sums:
        if rival == leader:
            continue
        diff = {
            k: w * (matrix[leader][k] - matrix[rival][k]) for k, w in weights.items()
        }
        gap = sums[leader] - sums[rival]
        scale = sum(map(abs, diff.values()))
        if gap < scale:
            radius = Fraction(gap, scale)
            risks.append(
                {
                    "rival": rival,
                    "critical_pct": round(float(100 * radius), 5),
                    "at_risk": 100 * gap <= pct * scale,
                    "decrease": [k for k, d in diff.items() if d > 0],
                    "increase": [k for k, d in diff.items() if d < 0],
                }
            )
    return sorted(risks, key=lambda risk: risk["critical_pct"])


def _matrix(scores, options, weights):
    return {
        o: {k: sum(row[o][k] for row in scores.values()) for k in weights}
        for o in options
    }


def _disagreements(options, weights, scores):
    """Locate opposing assessments, not just different absolute scoring scales."""
    result = []
    for a, b in combinations(options, 2):
        for criterion, weight in weights.items():
            gaps = {
                r: row[a][criterion] - row[b][criterion] for r, row in scores.items()
            }
            if not gaps or min(gaps.values()) >= 0 or max(gaps.values()) <= 0:
                continue
            result.append(
                {
                    "a": a,
                    "b": b,
                    "criterion": criterion,
                    "for_a": [r for r, d in gaps.items() if d > 0],
                    "for_b": [r for r, d in gaps.items() if d < 0],
                    "spread": weight * (max(gaps.values()) - min(gaps.values())),
                }
            )
    # Prioritize a few concrete questions. Spread never contributes to the vote.
    return sorted(result, key=lambda x: -x["spread"])[:3]


def _coverage(votes, cfg):
    ids = sorted({k for v in votes.values() for k in v["sources"]})
    distinct = {" ".join(cfg["evidence"][k].split()) for k in ids}
    models = {}
    for role, vote in votes.items():
        if vote.get("model"):
            models.setdefault(vote["model"], []).append(role)
    return {
        "used": ids,
        "distinct_texts": len(distinct),
        "uncited": [
            r for r, v in votes.items() if v["scores"] is not None and not v["sources"]
        ],
        "models": models,
    }


def tally(cfg, votes, blocks=None):
    weights, options = cfg["criteria"], cfg["options"]
    total = sum(weights.values())
    scores = {r: v["scores"] for r, v in votes.items() if v["scores"] is not None}
    n = len(scores)
    values = {
        r: {o: sum(w * row[o][k] for k, w in weights.items()) for o in options}
        for r, row in scores.items()
    }
    prefs = {r: leaders(values[r]) if r in values else None for r in votes}
    sums = {o: sum(v[o] for v in values.values()) for o in options}
    mean = leaders(sums) if n else []
    leader = mean[0] if len(mean) == 1 else None
    matrix = _matrix(scores, options, weights)
    rows = (
        [
            {
                "option": o,
                "score": round(sums[o] / (n * total), 3),
                "criteria": {k: round(x / n, 2) for k, x in matrix[o].items()},
                "first": sum(p == [o] for p in prefs.values()),
            }
            for o in sorted(options, key=lambda o: -sums[o])
        ]
        if n
        else []
    )
    if blocks is None:
        blocks = [
            {"option": o, "role": r, "reason": why}
            for r, v in votes.items()
            for o, why in v["blocks"].items()
        ]
    coverage = _coverage(votes, cfg)
    checks = _comparisons(options, values, total) if n else {}
    checks["disagreements"] = _disagreements(options, weights, scores)
    checks["mean"] = mean
    checks["conflict"] = bool(
        n and any(checks[key] != mean for key in ("median", "borda", "condorcet"))
    )
    checks["leave_one_out"] = {}
    checks["weight_pct"] = cfg.get("weight_pct", 10)
    checks["stress"] = []
    checks["fragile_roles"] = []
    sensitive = {}
    if n > 1:
        for role, row in values.items():
            top = leaders({o: sums[o] - row[o] for o in options})
            if top != mean:
                checks["leave_one_out"][role] = top
    if leader and len(weights) > 1:
        for k, w in weights.items():
            top = leaders({o: sums[o] - w * matrix[o][k] for o in options})
            if top != mean:
                sensitive[k] = top
        pct = checks["weight_pct"]
        checks["stress"] = _stress(weights, sums, matrix, leader, pct)
        for role, row in values.items():
            if prefs[role] == mean and any(
                r["at_risk"] for r in _stress(weights, row, scores[role], leader, pct)
            ):
                checks["fragile_roles"].append(role)

    if not n:
        status = "insufficient"
    elif not leader:
        status = "tie"
    elif any(b["option"] == leader for b in blocks):
        status = "blocked"
    elif n != len(cfg["roles"]):
        status = "insufficient"
    elif not all(p == mean for p in prefs.values()):
        status = "disputed"
    elif cfg.get("require_sources") and coverage["uncited"]:
        status = "missing_sources"
    elif checks["fragile_roles"] or any(r["at_risk"] for r in checks["stress"]):
        status = "fragile"
    else:
        status = "unanimous"
    return {
        "sensitivity": sensitive,
        "outcome": status,
        "leader": leader,
        "ranking": rows,
        "preferences": prefs,
        "voters": n,
        "blocks": blocks,
        "checks": checks,
        "coverage": coverage,
    }
