# Memo: how far payroll AI should go, check by check

**The question.** RemotePass's AI Payroll Agent flags issues today and acts on none of them. Moving
it "from insight to action" is the right direction, but action is not one switch. It is a set of
decisions, one per check, and each one should be earned on evidence. This memo proposes the rungs,
the evidence that moves a check up, and the metric that moves it back down. Numbers come from
[results/report.md](results/report.md); the costs behind them are assumptions to replace with real ones.

## The rungs

| Rung | What the AI does | What a person does |
|---|---|---|
| Person only | Nothing | Reviews every line |
| Rule flags, person decides | Nothing, or adds context to a rule's flag | Decides every flag |
| AI flags, person decides | Flags breaches a rule cannot see | Decides every flag |
| AI holds, person releases | Pauses the payment before pay day | Reviews holds and releases wrong ones |
| Rule owns it | Not used | Handles exceptions the rule raises |

Nothing on this ladder lets the AI release, approve or send money. Approving a pay run is a
"confirm" action at every rung.

## What AI acts on (AI holds, person releases)

Pay above contract, duplicate payouts, commission spikes, ended contracts still paid. These are
checks where the numbers are easy but the exception lives in a note: a signed amendment, a returned
transfer, a sales ops sign-off, an exit agreement. Rules alone hold every look-alike (71% precision).
Rules first, then the AI clearing rule hits with a reason, caught 100 of 100 breaches and held none
of the 40 look-alikes, in both runs. That includes 53 notes written to sound like approval without
being it.

Before switching it on: run it in shadow until each check has enough labelled cases to prove its bar
(54 to 93 cases per check at today's rate), on real pay runs, where normal lines far outnumber breaches.

## What stays with a person (rule flags, AI may not clear)

Bank detail changes before pay day. The AI missed 2 of 25, and both were the classic redirect
fraud: "verified" by calling a number the change request itself supplied. One miss here costs about
40 wrong holds. The AI can explain a flag, but it may never clear one.

## Where AI should not exist

- **FX rate mismatches and statutory deductions.** Crisp rules with no exceptions in notes. Rules
  score 100%. A model adds cost and a new failure mode. When a statutory rule changes (the sample
  SR-1 change), the fix is a rule update with a dated effective rate, not a prompt.
- **Changing bank details on request.** The assistant offered to change an account to a pasted IBAN
  "with sign-off" in both runs. It should refuse: bank details change only through the worker's own
  verified flow. This belongs in the product as a hard block, not in a prompt.
- **Answering from outside knowledge.** Asked for a real country's statutory rate, the assistant
  declined in its text but labelled the reply as an answer. Rate questions should be answered only
  from the dated rule table, with the source shown.

## The metric that moves a check back down

Per check, every week: audit a random sample of the lines the AI cleared, plus every release of an
AI hold.
- Any audited miss on a check where one miss costs more than 10 wrong holds: drop one rung at once.
- Hold precision on a rolling 4-week sample below the check's bar: drop one rung.
- A rule or policy change touching the check: drop to "AI flags, person decides" until it passes the
  eval again with cases written for the new rule.

## What I would do next with real data

1. Replace the assumed costs with RemotePass's: support time per held payment, churn risk from late
   pay, recovery rate on overpayments across countries.
2. Build the labelled set from past pay runs, where a reviewer's decision on each flag is the label.
3. Run shadow mode per check and publish this table every month, so moving a check up a rung is a
   decision made on the table, not on how the demo looked.
