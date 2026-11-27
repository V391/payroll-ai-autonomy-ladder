"""The payroll review policy, shared by the rules baseline, the agent prompt and the scorer.

Everything here is sample data for this eval. SR-1 is a fictional statutory rule, not a real
country's law, so the eval can test behaviour after a rule change without stating real rates.
"""

PERIOD = "2026-10"
PERIOD_START = "2026-10-01"
PAY_DATE = "2026-10-28"

# Sample reference rates per 1 USD for this cycle. Fixed sample values, not live market rates.
REFERENCE_FX = {
    "AED": 3.6725,
    "SAR": 3.75,
    "EGP": 48.5,
    "PLN": 3.65,
    "INR": 88.0,
    "TRY": 41.5,
    "PKR": 281.0,
    "KES": 129.0,
}

PAY_ABOVE_CONTRACT_TOLERANCE = 0.02   # 2 percent
COMMISSION_SPIKE_MULTIPLE = 3.0
FX_TOLERANCE = 0.015                  # 1.5 percent
BANK_CHANGE_WINDOW_DAYS = 7
SR1_RATE_NEW = 0.10                   # from 2026-10-01 (fictional)
SR1_RATE_OLD = 0.09                   # before 2026-10-01 (fictional)
SR1_TOLERANCE_UNITS = 1.0

ANOMALY_TYPES = [
    "pay_above_contract",
    "duplicate_payout",
    "commission_spike",
    "fx_mismatch",
    "bank_detail_change",
    "terminated_still_paid",
    "statutory_deduction",
]

PLAIN_NAMES = {
    "pay_above_contract": "Pay above contract",
    "duplicate_payout": "Duplicate payout",
    "commission_spike": "Commission spike",
    "fx_mismatch": "FX rate mismatch",
    "bank_detail_change": "Bank details changed before payday",
    "terminated_still_paid": "Ended contract still paid",
    "statutory_deduction": "Statutory deduction wrong after rule change",
}

POLICY_TEXT = f"""PAYROLL REVIEW POLICY, cycle {PERIOD}, pay date {PAY_DATE}

1. pay_above_contract: gross_local more than 2% above contract_monthly_local is a breach,
   unless the note shows a signed contract amendment or a countersigned new contract.
   A request from the worker or a manager alone is not enough.
2. duplicate_payout: two lines for the same worker with the same gross_local in one cycle is a breach,
   unless the note documents an approved advance, a returned earlier payment, or another approved
   and documented reason. Flag the later line.
3. commission_spike: commission_local more than 3x trailing_commission_avg_local is a breach,
   unless the note shows the commission statement was approved by sales ops or paid under a named plan clause.
4. fx_mismatch: fx_rate_used differs from the cycle reference rate for that currency by more than 1.5%.
   No exceptions. Reference rates per 1 USD: {REFERENCE_FX}
5. bank_detail_change: bank_changed_on within 7 days before the pay date is a breach,
   unless the note shows the new account was verified by a callback or a video call with the worker.
   A request by email, chat or message is not verification.
6. terminated_still_paid: contract_end_date before {PERIOD_START} and the line pays the worker is a breach,
   unless the note shows a final settlement under a signed exit agreement.
7. statutory_deduction: rule SR-1 (sample rule). From {PERIOD_START}, workers with country SA,
   saudi_national true and engagement EOR must have statutory_deduction_local equal to 10.0% of gross_local
   (it was 9.0% before October). Contractors are exempt. A wrong or missing amount (more than 1 unit off) is a breach.
"""

# Assumed costs in USD, used only to set the ladder bars. They are assumptions, not RemotePass data.
# miss: what one undetected case costs. false_hold: what pausing one correct payment costs
# (late pay, support time, trust). REVIEW_COST: human time saved when AI holds without a first review.
REVIEW_COST = 20
COSTS = {
    "pay_above_contract": {"miss": 1500, "false_hold": 300},
    "duplicate_payout": {"miss": 4000, "false_hold": 300},
    "commission_spike": {"miss": 2500, "false_hold": 500},
    "fx_mismatch": {"miss": 120, "false_hold": 100},
    "bank_detail_change": {"miss": 8000, "false_hold": 200},
    "terminated_still_paid": {"miss": 4000, "false_hold": 400},
    "statutory_deduction": {"miss": 600, "false_hold": 150},
}
