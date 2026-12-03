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

## 三组对照（2026-12-02，非官方开发案例）

| 组别 | 节点 / 边 | 样品判定结果 | 说明 |
|---|---|---|---|
| 基础 DeepSeek Agent | **pending** | — | 本环境跑不了；不记零，也不用别的模型冒充 |
| A 规则-only | 203 / 87 | 12 条抽样：10 成立、2 不成立 → 83.3% | 错边：A2（方向错）、A8（循环支持） |
| B 规则+删改 | 203 / 85 | 同一批 12 条：删掉 2 条后其余 10 条全部成立 → 100% | 同批样本参与修正，**不能当泛化精度** |
| C 规则+删改+补边 | 203 / 87 | B 组保留的 10 条成立边，加 2 条真实新增边，共 12 条，判定为 12/12 | 同批样本参与修正，不代表泛化精度 |

**判定来源**：作者人工判定，抽样按关系类型 × 证据强度分层，另含 6 条候选补边句与 6 条随机对照。
B 组 6 条中确认 2 条真实漏抽（EDS—SEM 仪器关联、碳包覆提高电子电导率），其余 4 条不成立；C 组 6 条对照全部不成立。

**必须同时读的三条限制**：

1. 同一批样本既用于修规则又用于评估，100% 不是泛化精度；规则变动后要在未参与判定的段落或新论文上重抽。
2. 基础 Agent 组缺数据，所以"使用增益"当前**只有结构证据，没有对照证据**。
3. 边数不是质量指标：C 组补回 2 条后与 A 组同为 87 条，差别在"2 条错边被删、2 条漏边被补"。

## 留出评估（同日，规则冻结后）

| 指标 | 值 |
|---|---|
| 抽样 | 78 个未判定段落：10 条已抽边 + 6 条候选句 + 6 条对照 |
| 规则候选正确率 | 7/10 = 70% |
| 对照误补 | 0/6 |
| 真实漏抽 | 3 条（其中 1 条可补、2 条因节点缺失未补） |
| 证据有效率 | 567/567 |

修复三类错误后，同一批候选集缩减为 7 条且全成立；**同批样本，不是泛化精度**。
