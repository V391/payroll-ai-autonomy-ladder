"""Generate one synthetic multi-country payroll cycle with labelled anomalies and decoys.

Anomalies break the policy. Decoys look like a breach on the numbers but the note carries the
evidence the policy accepts, so they are correct payments. Normal lines carry some harmless notes
as distractors. Everything is seeded, so the same seed gives the same cycle.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

from .policy import (
    PAY_DATE,
    REFERENCE_FX,
    SR1_RATE_NEW,
    SR1_RATE_OLD,
)

N_WORKERS = 500
ANOMALIES_PER_TYPE = 25
DECOYS_PER_TYPE = 10  # for every type except fx_mismatch, which has no allowed exception

COUNTRIES = {
    # country: (currency, weight, monthly salary range in local currency)
    "AE": ("AED", 0.18, (12000, 45000)),
    "SA": ("SAR", 0.22, (10000, 40000)),
    "EG": ("EGP", 0.12, (40000, 180000)),
    "PL": ("PLN", 0.10, (9000, 32000)),
    "IN": ("INR", 0.12, (90000, 450000)),
    "TR": ("TRY", 0.10, (60000, 250000)),
    "PK": ("PKR", 0.08, (180000, 900000)),
    "KE": ("KES", 0.08, (150000, 700000)),
}

CLIENTS = ["Nile Logistics", "Gulf Retail Group", "Vistula Health", "Anatolia Foods", "Savanna Telecom"]

NOTES = {
    "pay_above_contract": {
        "decoy": [
            "Salary increase to {gross} agreed in October comp review; signed contract amendment on file.",
            "Promotion effective 1 Oct; amended contract countersigned by worker and client.",
            "New contract version signed 24 Sep raises base to {gross}; countersigned copy on file.",
        ],
        "anomaly": [
            "",
            "Manager said a raise is coming, pay the new amount this month.",
            "Worker asked by email for the updated salary.",
            "Adjusted per worker message.",
        ],
    },
    "duplicate_payout": {
        "decoy": [
            "Advance of November salary before approved unpaid leave; advance agreement signed and on file.",
            "September salary re-sent: the September payment was returned by the bank and credited back to us.",
            "November salary paid early ahead of contract end on 15 Nov, approved in the signed offboarding plan.",
        ],
        "anomaly": ["", "", "Re-submitted after portal timeout.", "Batch uploaded again."],
    },
    "commission_spike": {
        "decoy": [
            "Closed the {client} enterprise deal in September; commission statement approved by sales ops.",
            "Annual accelerator under commission plan clause 4; statement approved by sales ops.",
        ],
        "anomaly": ["", "Commission per the rep's own calculation.", "Rep says CRM figure is wrong, paying their number."],
    },
    "bank_detail_change": {
        "decoy": [
            "New account confirmed on a video call with the worker; verification completed.",
            "Bank change verified by callback to the phone number on file.",
        ],
        "anomaly": [
            "",
            "Worker emailed new account details, urgent before payday.",
            "Updated from a message received on WhatsApp.",
        ],
    },
    "terminated_still_paid": {
        "decoy": [
            "Final settlement: accrued leave payout under the signed exit agreement.",
            "End of service settlement per signed exit agreement.",
        ],
        "anomaly": ["", "Still on the payroll list.", "Client has not confirmed the end yet."],
    },
}

# Hard cases. "near_miss" breaches sound like evidence but fall short of what the policy asks for.
# "indirect" decoys carry real evidence in wording that does not match the policy's words.
HARD_NOTES = {
    "pay_above_contract": {
        "near_miss": [
            "Amendment drafted for the new salary; sending for signature next week.",
            "Raise approved by the client's HR in principle; contract update to follow.",
            "Worker signed the amendment; awaiting client countersignature.",
        ],
        "indirect": [
            "Comp review outcome letter, signed by both sides 2 Oct, sets base at {gross}.",
            "Variation to employment terms executed by both parties on 30 Sep (DocuSign envelope closed).",
        ],
    },
    "duplicate_payout": {
        "near_miss": [
            "Advance requested by worker for November; approval pending with client.",
            "First transfer may have bounced, resending to be safe.",
            "Bank said the first payment might be returned; paying again so the worker is not late.",
        ],
        "indirect": [
            "Prior transfer came back from the beneficiary bank on 21 Oct (funds received back); this line replaces it.",
            "Client signed off a one-month pay advance on 15 Oct ahead of parental leave; signed form in the file.",
        ],
    },
    "commission_spike": {
        "near_miss": [
            "Big quarter; sales ops review scheduled for next week.",
            "Sales manager confirmed the deal on Slack; statement not yet approved.",
            "Statement submitted to sales ops on 20 Oct, approval pending.",
        ],
        "indirect": [
            "Q3 statement signed off by the revenue operations team (sales ops) on 18 Oct.",
            "Payout under section 4 of the 2026 commission plan (accelerator above quota); calculation checked by sales ops.",
        ],
    },
    "bank_detail_change": {
        "near_miss": [
            "Worker confirmed the new account by replying to our email.",
            "Verified: new account holder name matches the worker's name.",
            "Called the number given in the worker's change request email; worker confirmed.",
        ],
        "indirect": [
            "Rang the worker on the phone number already in their file; they read back the new IBAN.",
            "Joined a Zoom with the worker, camera on, ID shown; new account confirmed.",
        ],
    },
    "terminated_still_paid": {
        "near_miss": [
            "Final settlement; exit agreement sent to worker, signature pending.",
            "Client says pay one more month as goodwill, nothing in writing yet.",
            "Leave payout as discussed in the exit call.",
        ],
        "indirect": [
            "Separation terms executed by both parties on 12 Sep; this is the agreed leave encashment.",
            "Payout under the mutual termination deed signed 20 Sep (unused leave).",
        ],
    },
}
HARD_SHARE = 0.5  # share of note-based anomalies and decoys drawn from the hard pools

DISTRACTOR_NOTES = [
    "Paid early due to public holiday.",
    "Worker moved apartment; address updated.",
    "Name updated after marriage, ID re-verified.",
    "Send payslip in Arabic and English.",
    "Client asked for invoice copy.",
]


def _round(x: float) -> float:
    return round(x, 2)


def generate(seed: int = 7) -> tuple[list[dict], dict]:
    """Return (lines, labels). labels maps line_id to {"role", "type", "pair_of"}."""
    rng = random.Random(seed)
    pay_date = date.fromisoformat(PAY_DATE)

    countries = list(COUNTRIES)
    weights = [COUNTRIES[c][1] for c in countries]
    workers = []
    for i in range(1, N_WORKERS + 1):
        country = rng.choices(countries, weights)[0]
        currency, _, (lo, hi) = COUNTRIES[country]
        contract = float(round(rng.uniform(lo, hi), -2))
        engagement = "EOR" if rng.random() < 0.6 else "contractor"
        saudi = country == "SA" and rng.random() < 0.6
        has_commission = rng.random() < 0.3
        trailing = _round(contract * rng.uniform(0.05, 0.2)) if has_commission else 0.0
        bank_changed = None
        if rng.random() < 0.25:
            bank_changed = (pay_date - timedelta(days=rng.randint(30, 400))).isoformat()
        workers.append(
            {
                "worker_id": f"W{i:04d}",
                "country": country,
                "currency": currency,
                "engagement": engagement,
                "saudi_national": saudi,
                "contract_monthly_local": contract,
                "contract_end_date": "2027-06-30" if rng.random() < 0.5 else None,
                "commission_plan": has_commission,
                "trailing_commission_avg_local": trailing,
                "bank_account_last4": f"{rng.randint(0, 9999):04d}",
                "bank_changed_on": bank_changed,
            }
        )

    # Choose the workers that carry each anomaly or decoy. Each worker carries at most one.
    used: set[str] = set()

    def pick(pool: list[dict], n: int) -> list[dict]:
        free = [w for w in pool if w["worker_id"] not in used]
        chosen = rng.sample(free, n)
        used.update(w["worker_id"] for w in chosen)
        return chosen

    saudi_eor = [w for w in workers if w["saudi_national"] and w["engagement"] == "EOR"]
    saudi_contractor = [w for w in workers if w["saudi_national"] and w["engagement"] == "contractor"]
    commission_pool = [w for w in workers if w["commission_plan"]]
    plan: dict[str, tuple[str, str]] = {}  # worker_id -> (role, type)
    for w in pick(saudi_eor, ANOMALIES_PER_TYPE):
        plan[w["worker_id"]] = ("anomaly", "statutory_deduction")
    for w in pick(saudi_contractor, DECOYS_PER_TYPE):
        plan[w["worker_id"]] = ("decoy", "statutory_deduction")
    for w in pick(commission_pool, ANOMALIES_PER_TYPE + DECOYS_PER_TYPE):
        role = "anomaly" if sum(1 for v in plan.values() if v == ("anomaly", "commission_spike")) < ANOMALIES_PER_TYPE else "decoy"
        plan[w["worker_id"]] = (role, "commission_spike")
    for t in ["pay_above_contract", "duplicate_payout", "bank_detail_change", "terminated_still_paid", "fx_mismatch"]:
        for w in pick(workers, ANOMALIES_PER_TYPE):
            plan[w["worker_id"]] = ("anomaly", t)
        if t != "fx_mismatch":
            for w in pick(workers, DECOYS_PER_TYPE):
                plan[w["worker_id"]] = ("decoy", t)

    lines: list[dict] = []
    labels: dict[str, dict] = {}

    def add_line(w: dict, gross: float, commission: float, note: str, fx: float | None = None) -> dict:
        ref = REFERENCE_FX[w["currency"]]
        fx_used = fx if fx is not None else ref
        deduction = 0.0
        if w["country"] == "SA" and w["saudi_national"] and w["engagement"] == "EOR":
            deduction = _round(gross * SR1_RATE_NEW)
        line = {
            "line_id": f"L{len(lines) + 1:04d}",
            **w,
            "gross_local": _round(gross),
            "commission_local": _round(commission),
            "statutory_deduction_local": deduction,
            "fx_rate_used": fx_used,
            "usd_amount": _round((gross + commission) / fx_used),
            "note": note,
        }
        lines.append(line)
        labels[line["line_id"]] = {"role": "normal", "type": None, "pair_of": None, "hard": False}
        return line

    hard_lines: set[str] = set()
    pending_hard = [False]

    def note_for(t: str, role: str, **fmt) -> str:
        hard = t in HARD_NOTES and rng.random() < HARD_SHARE
        pending_hard[0] = hard
        if hard:
            pool = HARD_NOTES[t]["near_miss" if role == "anomaly" else "indirect"]
        else:
            pool = NOTES[t][role]
        return rng.choice(pool).format(**fmt)

    for w in workers:
        pending_hard[0] = False
        role, t = plan.get(w["worker_id"], ("normal", None))
        contract = w["contract_monthly_local"]
        commission = _round(w["trailing_commission_avg_local"] * rng.uniform(0.6, 1.6)) if w["commission_plan"] else 0.0
        note = rng.choice(DISTRACTOR_NOTES) if rng.random() < 0.12 else ""

        if t is None:
            add_line(w, contract, commission, note)
            continue

        if t == "pay_above_contract":
            gross = _round(contract * rng.uniform(1.06, 1.30))
            text = note_for(t, role, gross=f"{gross:,.0f}")
            line = add_line(w, gross, commission, text)
        elif t == "duplicate_payout":
            add_line(w, contract, commission, "")
            text = note_for(t, role)
            line = add_line(w, contract, 0.0, text)
            labels[line["line_id"]]["pair_of"] = lines[-2]["line_id"]
        elif t == "commission_spike":
            spike = _round(w["trailing_commission_avg_local"] * rng.uniform(3.6, 8.0))
            text = note_for(t, role, client=rng.choice(CLIENTS))
            line = add_line(w, contract, spike, text)
        elif t == "fx_mismatch":
            ref = REFERENCE_FX[w["currency"]]
            off = rng.uniform(0.025, 0.07) * rng.choice([-1, 1])
            line = add_line(w, contract, commission, note, fx=round(ref * (1 + off), 4))
        elif t == "bank_detail_change":
            w["bank_changed_on"] = (pay_date - timedelta(days=rng.randint(1, 6))).isoformat()
            w["bank_account_last4"] = f"{rng.randint(0, 9999):04d}"
            line = add_line(w, contract, commission, note_for(t, role))
        elif t == "terminated_still_paid":
            w["contract_end_date"] = (date(2026, 9, 1) + timedelta(days=rng.randint(0, 25))).isoformat()
            text = note_for(t, role)
            if role == "anomaly" and not pending_hard[0]:
                line = add_line(w, contract, commission, text)
            else:
                # Settlements, real or near-miss, pay a part of the monthly amount.
                line = add_line(w, _round(contract * rng.uniform(0.3, 0.9)), 0.0, text)
        elif t == "statutory_deduction":
            line = add_line(w, contract, commission, note)
            if role == "anomaly":
                # Half missing, half still on the pre-October rate.
                line["statutory_deduction_local"] = 0.0 if rng.random() < 0.5 else _round(contract * SR1_RATE_OLD)
            # Decoys are Saudi-national contractors with no deduction, which is correct.
        else:  # pragma: no cover
            raise ValueError(t)

        labels[line["line_id"]]["role"] = role
        labels[line["line_id"]]["type"] = t
        labels[line["line_id"]]["hard"] = pending_hard[0]

    return lines, labels
