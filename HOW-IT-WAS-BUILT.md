# How it was built

The steps in the order they were done. Someone could rebuild the repo from an empty folder with
these steps alone.

## 1. Sources read

- RemotePass AI Payroll Agent page, https://www.remotepass.com/ai-payroll-agent: the agent reviews
  a pay run and flags issues, and nothing is approved or held automatically.
- Ask AI launch coverage, https://intlbm.com/2025/09/12/remotepass-launches-ask-ai-to-ease-decision-making/:
  next it will move beyond insights to action, including approving payroll.
- The job posting for Product Manager, AI, which asks where AI should automate payroll and
  compliance work, where humans stay in control, and where AI should not exist at all.

## 2. Policy and costs

`src/ladder/policy.py` holds the seven checks, their thresholds, what evidence clears each one,
the sample FX reference rates, the fictional SR-1 rule, and the assumed costs (miss, wrong hold,
$20 review). Every other file reads from it.

## 3. Sample data

`src/ladder/generate.py`, seed 7: 500 workers across AE, SA, EG, PL, IN, TR, PK, KE, 60% EOR,
40% contractors. Each check gets 25 breaches and, except FX, 10 decoys (look like a breach, note
carries the evidence). Half of the note-based cases use hard notes: near-miss breaches (sound like
evidence, are not) and indirect decoys (real evidence in other words). 300 lines stay normal, some
with harmless notes. Output: `data/payroll_cycle.json` (535 lines) and `data/labels.json`.

## 4. Rules baseline

`src/ladder/rules.py` applies the thresholds to structured fields only. It does not read notes.

## 5. AI review agent

`src/ladder/agent.py` sends the policy as the system prompt and the lines in chunks of about 40,
with every line of one worker in the same chunk, and asks for JSON flags. `src/ladder/llm.py`
calls the Claude Code CLI in print mode with no tools, no MCP servers and no local settings or
memory files, so the model sees only the prompt. Model: claude-sonnet-5-5. Every raw answer is
saved in `results/raw`.

## 6. Scoring and the ladder

`src/ladder/score.py`: precision and recall per check, Wilson 95% lower bounds, a third design
(rules first, AI keeps only the rule hits it also judges a breach), the hold and recall bars from
the costs, the miss guard, and the labelled cases needed to confirm a hold.

## 7. Questions

`src/ladder/questions.py`: 16 requests over the same policy and a per-country summary, each
graded on behaviour (answer, refuse, confirm) and, for answers, on the value.

## 8. Runs

1. `python run.py` with plainly worded notes. Every check scored 100%, so the test was too easy.
   Kept in `results/v1_easy_notes`.
2. Added the hard notes (step 3) and ran `python run.py` again: 2 agent runs of 14 chunks, 2 runs of
   16 questions. Model cost of all calls: $1.13.
3. Added the miss guard after reading the two bank change misses, then `python run.py --replay`
   to rescore the same saved answers. No model call was repeated.

## 9. Tests

`python -m pytest -q`: 12 tests on the generator, rules, scoring, Wilson bound, bars, rungs,
miss guard, hybrid design and grading.

## Where every number comes from

| Number | File |
|---|---|
| 535 lines, 175 breaches, 60 decoys | `results/summary.json` counts |
| Catch rates, decoys cleared, hard cases | `results/report.md`, from `summary.json` agent_runs and rules |
| The 2 bank change misses and their note | `results/agent_errors.json` |
| Ladder, bars, miss guard, cases to confirm | `results/summary.json` ladder |
| Question results | `results/summary.json` questions |
| Model and cost | `results/summary.json` models and model_cost_usd |
