# Query guide

The brief asks for "至少 3 个真实查询，展示结果子图、支撑证据以及无法确定的关系".
The skill ships three queries that only a correctly aligned cross-paper graph can
answer, and they run automatically on every `run`.

## Evidence policy: direct by default

Weak edges (`evidence_strength: supported`) stay in the graph and in every export,
but **default answers use `direct` evidence only**. Each result reports the policy:

```json
"evidence_policy": {
  "default": "direct_only",
  "include_supported": false,
  "supported_edges_in_graph": 11,
  "note": "supported edges stay in the graph and in exports; they are excluded from default answers"
}
```

To include them on purpose: `python3 scripts/kg.py query --include-supported`.
This keeps a weak edge auditable without letting it answer a question by default.

## Built-in queries

| id | kind | question | why it is a real test of the graph |
|---|---|---|---|
| Q1 | `shared_methods` | 两篇论文共享哪些方法，各自证据在哪？ | needs method nodes merged across papers *and* per-paper evidence |
| Q2 | `material_identity` | 两篇论文中的材料是否同一对象，能否合并？ | needs the concept/instance split, otherwise everything collapses |
| Q3 | `comparable_claims` | 跨篇结论是否可比，哪些存在冲突或不可比？ | needs per-paper values kept apart; the honest answer is often "not comparable" |

Each result has the same envelope:

```json
{
  "query_id": "Q1",
  "kind": "shared_methods",
  "question": "…",
  "question_en": "…",
  "executed": true,
  "result": { "n_shared_methods": 9, "shared_methods": [ … ] },
  "evidence": [ {"source_id": "P1", "paragraph_id": "p20", "quote": "XRD"} ],
  "undetermined": [],
  "limitations": ["shared method vocabulary is not evidence that the two papers used identical instruments"]
}
```

`executed: true` means the query ran against the graph and the numbers come from
it. A query that cannot be answered returns `executed: true` with
`undetermined: [{reason}]` — never a guessed answer.

## What the demo case actually returns

- Q1 → 9 shared methods, each with one evidence record per paper and a merge
  basis (`acronym_expansion` for `XRD`, `controlled_vocabulary` for others).
- Q2 → ~20 shared material classes; per-paper instance lists; `do_not_merge`
  populated with the class-vs-instance and collision records.
- Q3 → shared metrics with per-paper values and conditions, and an explicit
  "not comparable" verdict.

## Custom queries

Write a JSON list and pass `--query-file`:

```json
[
  {"id": "Q4", "kind": "entity", "text": "LiFePO4",
   "question": "LiFePO4 在两篇论文中分别出现在哪里？"},
  {"id": "Q5", "kind": "neighbors", "node_id": "MAT:lifepo4",
   "question": "与 LiFePO4 直接相连的关系有哪些？"},
  {"id": "Q6", "kind": "evidence_for", "edge_id": "E:uses:1a2b3c4d",
   "question": "这条关系的原文证据是什么？"}
]
```

Supported kinds: `shared_methods`, `material_identity`, `comparable_claims`,
`entity`, `neighbors`, `evidence_for`. An unsupported kind returns
`executed: false` plus the list of valid kinds, so a caller can recover.

## Answering the case's own questions

Cases usually add their own questions in `task.md` or `case.json`. Do not force
them into a query kind. The flow is:

1. run the pipeline, open `graph.md` and `queries.json`;
2. for each case question, locate the relevant nodes/edges and copy their
   `source_id` + `paragraph_id` + `quote`;
3. write `answer.md` with one section per question and an inline citation after
   each claim;
4. if the graph does not contain the fact, write "材料未报告/无法判断" and point
   to `coverage_report.json`.

That keeps the narrative honest and the evidence machine-checkable.

## Query cost

All queries are pure in-memory graph traversals over a list of dicts; the whole
three-query set runs in milliseconds and costs zero model requests — which is the
main reason the skill fits a 64-request / 900-second budget.
