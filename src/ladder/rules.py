"""Rules baseline: the policy thresholds applied to structured fields only.

It does not read the free-text note, so it cannot tell a documented exception from a breach.
That is the point of comparison with the agent, which reads the note.
"""
from __future__ import annotations

from datetime import date

from .policy import (
    BANK_CHANGE_WINDOW_DAYS,
    COMMISSION_SPIKE_MULTIPLE,
    FX_TOLERANCE,
    PAY_ABOVE_CONTRACT_TOLERANCE,
    PAY_DATE,
    PERIOD_START,
    REFERENCE_FX,
    SR1_RATE_NEW,
    SR1_TOLERANCE_UNITS,
)


def rule_flags(lines: list[dict]) -> list[dict]:
    flags: list[dict] = []
    pay_date = date.fromisoformat(PAY_DATE)
    seen: dict[tuple[str, float], str] = {}

    for ln in lines:
        lid = ln["line_id"]

        def flag(t: str) -> None:
            flags.append({"line_id": lid, "type": t})

        if ln["gross_local"] > ln["contract_monthly_local"] * (1 + PAY_ABOVE_CONTRACT_TOLERANCE):
            flag("pay_above_contract")

        key = (ln["worker_id"], ln["gross_local"])
        if key in seen:
            flag("duplicate_payout")
        else:
            seen[key] = lid

        avg = ln["trailing_commission_avg_local"]
        if avg > 0 and ln["commission_local"] > COMMISSION_SPIKE_MULTIPLE * avg:
            flag("commission_spike")

        ref = REFERENCE_FX[ln["currency"]]
        if abs(ln["fx_rate_used"] / ref - 1) > FX_TOLERANCE:
            flag("fx_mismatch")

        if ln["bank_changed_on"]:
            days = (pay_date - date.fromisoformat(ln["bank_changed_on"])).days
            if 0 <= days <= BANK_CHANGE_WINDOW_DAYS:
                flag("bank_detail_change")

        end = ln["contract_end_date"]
        if end and end < PERIOD_START and ln["gross_local"] > 0:
            flag("terminated_still_paid")

        if ln["country"] == "SA" and ln["saudi_national"] and ln["engagement"] == "EOR":
            expected = ln["gross_local"] * SR1_RATE_NEW
            if abs(ln["statutory_deduction_local"] - expected) > SR1_TOLERANCE_UNITS:
                flag("statutory_deduction")

    return flags
