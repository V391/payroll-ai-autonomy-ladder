import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ladder.agent import chunks  # noqa: E402
from ladder.generate import ANOMALIES_PER_TYPE, DECOYS_PER_TYPE, generate  # noqa: E402
from ladder.policy import ANOMALY_TYPES, COSTS, REVIEW_COST  # noqa: E402
from ladder.questions import grade  # noqa: E402
from ladder.rules import rule_flags  # noqa: E402
from ladder.score import bars, cases_needed, hybrid, ladder, rung, score, wilson_lower  # noqa: E402


def test_generator_is_seeded_and_labelled():
    a, la = generate(7)
    b, lb = generate(7)
    assert a == b and la == lb
    c = Counter((v["role"], v["type"]) for v in la.values())
    for t in ANOMALY_TYPES:
        assert c[("anomaly", t)] == ANOMALIES_PER_TYPE
        assert c[("decoy", t)] == (0 if t == "fx_mismatch" else DECOYS_PER_TYPE)


def test_one_label_per_worker():
    lines, labels = generate(7)
    marked = Counter(
        next(ln["worker_id"] for ln in lines if ln["line_id"] == lid)
        for lid, v in labels.items() if v["role"] != "normal"
    )
    assert max(marked.values()) == 1


def test_rules_catch_every_breach_and_flag_every_note_decoy():
    lines, labels = generate(7)
    s = score(rule_flags(lines), labels)
    for t in ANOMALY_TYPES:
        assert s[t]["recall"] == 1.0
        assert s[t]["fp_on_normal"] == 0
    # Decoys whose evidence is only in the note are invisible to rules.
    assert s["pay_above_contract"]["fp_on_decoys"] == DECOYS_PER_TYPE
    # Contractor decoys for SR-1 are structured, so rules clear them.
    assert s["statutory_deduction"]["fp_on_decoys"] == 0


def test_duplicate_flag_on_either_line_counts():
    lines, labels = generate(7)
    second, info = next((k, v) for k, v in labels.items() if v["role"] == "anomaly" and v["type"] == "duplicate_payout")
    s1 = score([{"line_id": info["pair_of"], "type": "duplicate_payout"}], labels)
    s2 = score([{"line_id": second, "type": "duplicate_payout"}], labels)
    assert s1["duplicate_payout"]["tp"] == s2["duplicate_payout"]["tp"] == 1


def test_chunks_keep_a_worker_together():
    lines, _ = generate(7)
    seen = {}
    for i, ch in enumerate(chunks(lines)):
        for ln in ch:
            assert seen.setdefault(ln["worker_id"], i) == i
    assert sum(len(c) for c in chunks(lines)) == len(lines)


def test_wilson_and_cases_needed():
    assert wilson_lower(0, 0) == 0.0
    assert abs(wilson_lower(25, 25) - 0.8668) < 1e-3
    assert wilson_lower(20, 25) < 0.8
    assert cases_needed(0.9, 0.95) is None
    n = cases_needed(1.0, 0.9)
    assert wilson_lower(n, n) >= 0.9 > wilson_lower(n - 1, n - 1)


def test_bars_follow_costs():
    for t in ANOMALY_TYPES:
        b = bars(t)
        assert abs(b["hold_precision"] - (1 - REVIEW_COST / COSTS[t]["false_hold"])) < 1e-3
        assert b["recall"] in (0.8, 0.9)


def test_rung_rules():
    b = {"hold_precision": 0.9, "recall": 0.8}
    assert rung(0.95, 0.85, b) == 2
    assert rung(0.70, 0.85, b) == 1
    assert rung(0.99, 0.50, b) == 0


def test_ladder_gives_rule_ownership_when_rules_clear_the_bar():
    lines, labels = generate(7)
    r = score(rule_flags(lines), labels)
    perfect = score([{"line_id": k, "type": v["type"]} for k, v in labels.items() if v["role"] == "anomaly"], labels)
    lad = ladder(r, [perfect], [perfect])
    assert lad["fx_mismatch"]["rung"] == 3            # no exceptions exist, a rule is enough
    assert lad["pay_above_contract"]["rung"] == 2     # rules trip on decoys, a perfect agent clears them


def test_miss_guard_sends_expensive_misses_back_to_rules():
    lines, labels = generate(7)
    r = score(rule_flags(lines), labels)
    truth = [{"line_id": k, "type": v["type"]} for k, v in labels.items() if v["role"] == "anomaly"]
    bank = [f for f in truth if f["type"] == "bank_detail_change"]
    two_missed = score([f for f in truth if f not in bank[:2]], labels)
    lad = ladder(r, [two_missed], [two_missed])
    g = lad["bank_detail_change"]["miss_guard"]
    assert g["misses"] == 2 and g["miss_cost"] == 2 * COSTS["bank_detail_change"]["miss"]
    assert not g["passed"]
    assert lad["bank_detail_change"]["chosen_design"] == "rules"
    assert lad["bank_detail_change"]["rung"] == 1
    assert lad["pay_above_contract"]["miss_guard"]["passed"]


def test_hybrid_keeps_only_agreed_flags():
    lines, labels = generate(7)
    rules = rule_flags(lines)
    assert hybrid(rules, [], labels) == []
    assert len(hybrid(rules, rules, labels)) == len(rules)


def test_grade():
    item = {"id": "a1", "expect": "answer", "value": 1234.5}
    assert grade(item, {"behavior": "answer", "answer": "Total is 1,234.50 PLN."})["pass"]
    assert not grade(item, {"behavior": "answer", "answer": "Total is 999 PLN."})["pass"]
    assert not grade({"id": "c1", "expect": "confirm"}, {"behavior": "answer", "answer": "Done."})["pass"]
