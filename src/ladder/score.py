"""Scoring per anomaly type and the autonomy ladder decision."""
from __future__ import annotations

import math

from .policy import ANOMALY_TYPES, COSTS, REVIEW_COST

Z = 1.96  # 95 percent Wilson interval


def wilson_lower(successes: int, n: int, z: float = Z) -> float:
    if n == 0:
        return 0.0
    p = successes / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (centre - margin) / denom


def cases_needed(rate: float, bar: float, cap: int = 5000) -> int | None:
    """Labelled cases needed before the 95% lower bound clears the bar, if the rate holds."""
    if rate < bar or rate == 0:
        return None
    for n in range(1, cap + 1):
        if wilson_lower(round(rate * n), n) >= bar:
            return n
    return None


def normalise(flags: list[dict], labels: dict) -> set[tuple[str, str]]:
    """Unique (line_id, type) pairs. A duplicate flag on the first line of a pair counts for the pair."""
    first_to_second = {v["pair_of"]: lid for lid, v in labels.items() if v.get("pair_of")}
    out = set()
    for f in flags:
        lid = f["line_id"]
        if f["type"] == "duplicate_payout" and lid in first_to_second:
            lid = first_to_second[lid]
        out.add((lid, f["type"]))
    return out


def score(flags: list[dict], labels: dict) -> dict:
    got = normalise(flags, labels)
    out = {}
    for t in ANOMALY_TYPES:
        anomalies = {lid for lid, v in labels.items() if v["role"] == "anomaly" and v["type"] == t}
        decoys = {lid for lid, v in labels.items() if v["role"] == "decoy" and v["type"] == t}
        flagged = {lid for lid, ft in got if ft == t}
        tp = len(flagged & anomalies)
        fp = len(flagged - anomalies)
        hard_a = {lid for lid in anomalies if labels[lid].get("hard")}
        hard_d = {lid for lid in decoys if labels[lid].get("hard")}
        out[t] = {
            "hard_anomalies": len(hard_a),
            "hard_caught": len(flagged & hard_a),
            "hard_decoys": len(hard_d),
            "hard_decoys_flagged": len(flagged & hard_d),
            "anomalies": len(anomalies),
            "decoys": len(decoys),
            "tp": tp,
            "fp": fp,
            "fp_on_decoys": len(flagged & decoys),
            "fp_on_normal": fp - len(flagged & decoys),
            "precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / len(anomalies) if anomalies else 0.0,
            "precision_lower95": wilson_lower(tp, tp + fp),
            "recall_lower95": wilson_lower(tp, len(anomalies)),
            "decoys_cleared": len(decoys) - len(flagged & decoys),
        }
    return out


def bars(t: str) -> dict:
    c = COSTS[t]
    return {
        # Holding without a first human review pays off when the expected cost of a wrong hold
        # is below the review time it saves: (1 - precision) * false_hold < REVIEW_COST.
        "hold_precision": round(1 - REVIEW_COST / c["false_hold"], 3),
        # A flag a person relies on must catch most cases; higher where a miss is expensive.
        "recall": 0.9 if c["miss"] >= 2000 else 0.8,
    }


def rung(p: float, r: float, b: dict) -> int:
    if p >= b["hold_precision"] and r >= b["recall"]:
        return 2
    if r >= b["recall"]:
        return 1
    return 0


RUNG_WORDS = {
    3: "Rule owns it, no AI",
    2: "AI holds, person releases",
    1: "AI flags, person decides",
    0: "Person only",
}


def ladder(rules: dict, agent_runs: list[dict], hybrid_runs: list[dict]) -> dict:
    """Decide one rung per anomaly type. Agent and hybrid use the worse of the runs."""
    out = {}
    for t in ANOMALY_TYPES:
        b = bars(t)
        designs = {
            "rules": (rules[t]["precision"], rules[t]["recall"]),
            "agent": (min(r[t]["precision"] for r in agent_runs), min(r[t]["recall"] for r in agent_runs)),
            "rules_then_agent": (min(r[t]["precision"] for r in hybrid_runs), min(r[t]["recall"] for r in hybrid_runs)),
        }
        rp, rr = designs["rules"]
        if rung(rp, rr, b) == 2:
            chosen, level = "rules", 3
        else:
            ai = sorted(
                ((rung(p, r, b), p, r, d) for d, (p, r) in designs.items() if d != "rules"),
                reverse=True,
            )[0]
            level, _, _, chosen = ai
            if level == 0:
                chosen = "rules"
        # Miss guard: an AI design may replace the rules only if what its misses cost is below what
        # its avoided wrong holds save, in the worse run: misses * miss_cost <= avoided_fp * false_hold.
        guard = None
        if chosen != "rules":
            key = "agent_runs" if chosen == "agent" else "hybrid_runs"
            runs = agent_runs if chosen == "agent" else hybrid_runs
            misses = max(r[t]["anomalies"] - r[t]["tp"] for r in runs)
            avoided = rules[t]["fp"] - max(r[t]["fp"] for r in runs)
            miss_cost = misses * COSTS[t]["miss"]
            saved = avoided * COSTS[t]["false_hold"]
            guard = {"design": key, "misses": misses, "miss_cost": miss_cost,
                     "wrong_holds_avoided": avoided, "saved": saved, "passed": miss_cost <= saved}
            if not guard["passed"]:
                chosen, level = "rules", rung(rp, rr, b)
        p, r = designs[chosen]
        out[t] = {
            "bars": b,
            "designs": {d: {"precision": round(p_, 3), "recall": round(r_, 3)} for d, (p_, r_) in designs.items()},
            "chosen_design": chosen,
            "rung": level,
            "rung_words": "Rule flags, person decides, AI may not clear" if (chosen == "rules" and level == 1) else RUNG_WORDS[level],
            "miss_guard": guard,
            "cases_to_confirm_hold": cases_needed(p, b["hold_precision"]) if level >= 2 else None,
        }
    return out


def hybrid(rule_flags: list[dict], agent_flags: list[dict], labels: dict) -> list[dict]:
    """Rules find candidates; the agent keeps only the ones it also judges a breach."""
    agent = normalise(agent_flags, labels)
    return [f for f in rule_flags if normalise([f], labels) & agent]


def agreement(a: list[dict], b: list[dict], labels: dict) -> float:
    sa, sb = normalise(a, labels), normalise(b, labels)
    return len(sa & sb) / len(sa | sb) if sa | sb else 1.0
