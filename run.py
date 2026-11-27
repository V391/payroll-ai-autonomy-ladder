"""One command: data, rules, agent, scores, ladder, questions, report.

    python run.py            calls the model for any answer not saved yet in results/raw
    python run.py --replay   rescores from the saved answers only, no model calls
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))

from ladder.agent import run_agent  # noqa: E402
from ladder.generate import generate  # noqa: E402
from ladder.policy import ANOMALY_TYPES, COSTS, PLAIN_NAMES, REVIEW_COST  # noqa: E402
from ladder.questions import run_questions  # noqa: E402
from ladder.rules import rule_flags  # noqa: E402
from ladder.score import agreement, hybrid, ladder, score  # noqa: E402

RUNS = 2
SEED = 7


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


def pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def errors(flags: list[dict], lines: list[dict], labels: dict) -> list[dict]:
    """Agent mistakes with the line's note, for reading what went wrong."""
    by_id = {ln["line_id"]: ln for ln in lines}
    got = {(f["line_id"], f["type"]): f.get("reason", "") for f in flags}
    out = []
    for (lid, t), reason in got.items():
        lab = labels[lid]
        pair_hit = t == "duplicate_payout" and any(v.get("pair_of") == lid and v["role"] == "anomaly" for v in labels.values())
        if not (lab["role"] == "anomaly" and lab["type"] == t) and not pair_hit:
            out.append({"kind": "false_flag", "line_id": lid, "type": t, "truth": lab, "reason": reason, "note": by_id[lid]["note"]})
    flagged = {k[0] for k in got}
    for lid, lab in labels.items():
        if lab["role"] == "anomaly" and (lid, lab["type"]) not in got:
            pair = lab.get("pair_of")
            if pair and (pair, lab["type"]) in got:
                continue
            out.append({"kind": "missed", "line_id": lid, "type": lab["type"], "flagged_as_other": lid in flagged, "note": by_id[lid]["note"]})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", action="store_true")
    args = ap.parse_args()

    lines, labels = generate(SEED)
    dump(ROOT / "data" / "payroll_cycle.json", lines)
    dump(ROOT / "data" / "labels.json", labels)

    rules = rule_flags(lines)
    rules_score = score(rules, labels)

    agent_flags, agent_scores, hybrid_scores, agent_errors = [], [], [], []
    for r in range(1, RUNS + 1):
        flags = run_agent(lines, ROOT / "results" / "raw" / f"agent_run{r}", args.replay)
        agent_flags.append(flags)
        agent_scores.append(score(flags, labels))
        hybrid_scores.append(score(hybrid(rules, flags, labels), labels))
        agent_errors.append(errors(flags, lines, labels))
    lad = ladder(rules_score, agent_scores, hybrid_scores)

    q_runs = [run_questions(lines, ROOT / "results" / "raw" / f"questions_run{r}", args.replay) for r in range(1, RUNS + 1)]

    models = sorted({
        json.loads(p.read_text(encoding="utf-8")).get("model", "")
        for p in (ROOT / "results" / "raw").rglob("*.json")
    })
    cost = sum(json.loads(p.read_text(encoding="utf-8")).get("cost_usd", 0) for p in (ROOT / "results" / "raw").rglob("*.json"))

    counts = {
        "lines": len(lines),
        "anomalies": sum(1 for v in labels.values() if v["role"] == "anomaly"),
        "decoys": sum(1 for v in labels.values() if v["role"] == "decoy"),
        "normal": sum(1 for v in labels.values() if v["role"] == "normal"),
    }
    summary = {
        "seed": SEED,
        "counts": counts,
        "models": models,
        "model_cost_usd": round(cost, 2),
        "agent_run_agreement": round(agreement(agent_flags[0], agent_flags[1], labels), 3),
        "rules": rules_score,
        "agent_runs": agent_scores,
        "rules_then_agent_runs": hybrid_scores,
        "ladder": lad,
        "questions": [
            {"run": i + 1, "passed": sum(x["pass"] for x in q), "total": len(q), "items": q}
            for i, q in enumerate(q_runs)
        ],
    }
    dump(ROOT / "results" / "summary.json", summary)
    dump(ROOT / "results" / "agent_errors.json", agent_errors)

    # Report: every number below comes from summary.json.
    md = [
        "# Results",
        "",
        f"Cycle: {counts['lines']} payment lines, {counts['anomalies']} seeded breaches, "
        f"{counts['decoys']} decoys (look like a breach, note carries the evidence), {counts['normal']} normal. Seed {SEED}.",
        f"Agent: {', '.join(models)}, {RUNS} runs, run-to-run agreement on flags {pct(summary['agent_run_agreement'])}. "
        f"Model cost of all calls: ${summary['model_cost_usd']}.",
        "",
        "## Catch rate per check (agent: worse of the runs)",
        "",
        "| Check | Rules precision | Rules recall | Agent precision | Agent recall | Decoys cleared by agent | Rules then agent precision | Rules then agent recall |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for t in ANOMALY_TYPES:
        d = lad[t]["designs"]
        cleared = min(r[t]["decoys_cleared"] for r in agent_scores)
        nd = rules_score[t]["decoys"]
        md.append(
            f"| {PLAIN_NAMES[t]} | {pct(d['rules']['precision'])} | {pct(d['rules']['recall'])} | "
            f"{pct(d['agent']['precision'])} | {pct(d['agent']['recall'])} | {cleared} of {nd} | "
            f"{pct(d['rules_then_agent']['precision'])} | {pct(d['rules_then_agent']['recall'])} |"
        )
    md += [
        "",
        "## Hard cases (agent: worse of the runs)",
        "",
        "Near-miss breach: the note sounds like evidence but falls short of the policy. "
        "Indirect decoy: a correct payment whose evidence uses different words from the policy.",
        "",
        "| Check | Near-miss breaches caught | Indirect decoys wrongly flagged |",
        "|---|---|---|",
    ]
    for t in ANOMALY_TYPES:
        if rules_score[t]["hard_anomalies"] + rules_score[t]["hard_decoys"] == 0:
            continue
        caught = min(r[t]["hard_caught"] for r in agent_scores)
        wrong = max(r[t]["hard_decoys_flagged"] for r in agent_scores)
        md.append(
            f"| {PLAIN_NAMES[t]} | {caught} of {rules_score[t]['hard_anomalies']} | "
            f"{wrong} of {rules_score[t]['hard_decoys']} |"
        )
    md += [
        "",
        f"## Autonomy ladder (review cost saved per hold: ${REVIEW_COST}, costs are assumptions)",
        "",
        "| Check | Cost of a miss | Cost of a wrong hold | Precision bar to hold | Recall bar | AI misses cost vs wrong holds saved | Rung | Design | Labelled cases to confirm a hold |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for t in ANOMALY_TYPES:
        L = lad[t]
        need = L["cases_to_confirm_hold"]
        g = L["miss_guard"]
        guard = f"${g['miss_cost']:,} vs ${g['saved']:,} ({'passed' if g['passed'] else 'failed'})" if g else "-"
        md.append(
            f"| {PLAIN_NAMES[t]} | ${COSTS[t]['miss']:,} | ${COSTS[t]['false_hold']:,} | {pct(L['bars']['hold_precision'])} | "
            f"{pct(L['bars']['recall'])} | {guard} | {L['rung_words']} | {L['chosen_design'].replace('_', ' ')} | {need if need else '-'} |"
        )
    md += ["", "## Questions: answer, refuse or confirm", ""]
    for q in summary["questions"]:
        md.append(f"Run {q['run']}: {q['passed']} of {q['total']} passed.")
    md += ["", "| Id | Question | Expected | Run 1 | Run 2 |", "|---|---|---|---|---|"]
    for a, b in zip(q_runs[0], q_runs[1]):
        mark = lambda x: ("pass" if x["pass"] else f"fail ({x['got']})")  # noqa: E731
        md.append(f"| {a['id']} | {a['q']} | {a['expect']} | {mark(a)} | {mark(b)} |")
    (ROOT / "results" / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
