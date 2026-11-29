# Measuring the gain (baseline vs skill)

"使用增益" is 25 of 100 points and "增益可验证性" is 5 of them. The platform runs
both conditions on the same case, so the only thing worth shipping is a
comparison another person can reproduce.

## Protocol

Same input, same case, same output contract, two conditions:

| | condition A (baseline) | condition B (skill) |
|---|---|---|
| agent | no skill loaded | this skill loaded |
| prompt | the case's `task.md` | the same `task.md` |
| tools | whatever the harness gives | same harness + `scripts/kg.py` |
| output | `result.json` | `result.json` + graph + provenance |

Run each three times (the platform does three repetitions) and compare medians,
so a lucky sample does not become a claim.

## Five measurements

| # | metric | how to compute | baseline expectation | skill expectation |
|---|---|---|---|---|
| 1 | **evidence coverage** | share of nodes+edges with `source_id` + `paragraph_id` + quote that re-slices exactly | partial, free-text citations | 100 % by construction |
| 2 | **entity precision** | sample 20 entities, check each occurs verbatim in the cited paragraph | drops with long documents | high — mentions are extracted, not generated |
| 3 | **identity decisions** | count merges with a recorded basis, and collisions correctly kept apart | usually zero records, silent duplicates | every decision has a row |
| 4 | **query success** | number of the case's questions answered with a subgraph + evidence | answers in prose, evidence thin | 3+ executed queries, each with evidence |
| 5 | **cost** | wall time and model requests | many round trips of reading | 1 command, ~1–3 s, extraction costs 0 requests |

## The one command that produces the table

```bash
python3 scripts/ab_compare.py --baseline /tmp/run_a --skill /tmp/run_b
```

It reads both output directories and prints a side-by-side table:

```
metric                          baseline      skill
nodes                                  0        179
edges                                  0        127
quotes verified                      n/a   582/582 100.0%
edge types covered                   0/5        5/5
merges recorded                        0         46
collisions kept apart                  0          2
queries executed                       0          3
result.json present                   no        yes
```

If the baseline produced only prose, the zeros are the finding: the deliverable
is not comparable because the structure is missing.

## What this does not prove

- It does not prove the skill is better at *reading* a hard figure; it proves the
  output is structured, traceable and complete against the contract.
- Precision numbers depend on the sample drawn; publish the sample ids.
- The demo case is a development fixture, not an official case result. Never
  present its numbers as an evaluation score.

## Reproducibility checklist

- [ ] same input directory hash recorded for both conditions
- [ ] three repetitions, medians reported
- [ ] `provenance_report.json` archived with the numbers
- [ ] failing cases listed, not dropped
- [ ] no hand-edited `result.json`
