# Differentiation: what this skill does differently

Reviews ask "是否形成基础 Agent 或现有方案不具备的能力". This page states the
baseline honestly, names the closest existing projects, and lists the delta with
the artifact that proves it.

## The baselines

| baseline | what it does | why it is not enough here |
|---|---|---|
| base agent, no skill | reads both papers, answers in prose | no graph, no per-edge provenance, no identity decisions, no repeatable output |
| generic GraphRAG stacks (LightRAG, nano-graphrag, …) | LLM extracts entities/relations into a graph, answers by traversal | extraction is LLM-driven: non-deterministic, budget-hungry, and the edge cannot be re-verified against a paragraph |
| [Graphify](https://github.com/Graphify-Labs/graphify) | any folder → queryable graph; AST for code, LLM for docs; edges tagged `EXTRACTED / INFERRED / AMBIGUOUS` | built for codebases and human browsing; no paragraph-id provenance contract, no cross-paper identity policy, no `result.json` contract |
| prior same-track submission | 6 entity types, 15 relations, `voice`, `condition`, `comparisons`, merge/do-not-merge logs | extraction is delegated to the model on every run; the logs are self-reported, not recomputed |

Naming a baseline is not a criticism of it. The point is to state where this
skill is genuinely different, so the difference can be checked.

## Our delta, each with its proof

| # | delta | what the baseline cannot do | proof artifact |
|---|---|---|---|
| 1 | **Quotes are sliced, not written.** Every node and edge stores `char_start`/`char_end` and the validator re-slices the paragraph and compares byte for byte. | an LLM-written citation can be plausible and wrong; nothing catches it | `provenance_report.json` → `671/671, 100.0%` |
| 2 | **Two-tier identity is structural, not a prompt.** Concept nodes (Method/Metric/Material/Task) may merge with a recorded basis; instance nodes (Sample/Claim/Dataset) carry `source_id` in their id and therefore *cannot* collide. | merging is a judgement call that drifts between runs | `graph.json#merges`, `graph.json#kept_separate`, `rule: CLASS_VS_INSTANCE` |
| 3 | **Deterministic extraction (0 model requests).** Same input → byte-identical `graph.json`; the validator proves it by running twice. | LLM extraction varies run to run, so no A/B comparison can be trusted | `selfcheck` check `deterministic_graph` |
| 4 | **Incremental update proven, not promised.** Node ids are content-addressed; `diff` reports stable/added/renumbered counts. | adding a paper silently renumbers or re-derives the old graph | `update_log.json` → `nodes_stable 94, added 85, renumbered 0` |
| 5 | **Non-merge and non-assertion are first-class outputs.** Co-occurrence never becomes an edge; unreported values and conflicts stay in `uncertainty`/`undetermined`. | systems optimise for edge count, so weak edges look like knowledge | `coverage_report.json`, `queries.json#undetermined` |
| 6 | **The result is contract-driven.** `output_contract` fields are mapped by name; unmapped fields are reported instead of dropped. | a fixed schema silently loses case-specific fields | `contract_report.json` |

## What we deliberately do *not* build

- **No vector store.** Retrieval similarity is not evidence; a similarity score
  cannot be quoted back to a paragraph.
- **No AST/tree-sitter.** That solves code, not prose papers.
- **No community clustering.** Interesting, but no rubric line rewards it, and it
  would add a tunable parameter that breaks determinism.
- **No LLM inside the extraction loop.** 64 model requests and 900 seconds are
  the budget; spending them on extraction would make the run both slower and less
  reproducible, for no gain in verifiability.

## What we did borrow (and credit)

From Graphify: the `EXTRACTED / INFERRED / AMBIGUOUS` vocabulary for edge
epistemic status (mapped onto `evidence_strength: direct / supported /
candidate`), the single-page `GRAPH_REPORT` idea (god nodes, surprising links,
suggested questions), and the practice of shipping a worked example together with
an honest review of its mistakes (`examples/REVIEW.md`).

From the same-track submission: `voice` on every Claim node (`authors_own` /
`cited_other` / `unknown`, counted in `graph.json`), a `condition` field on every
edge (null when the source states none), and a `comparisons` list with a
three-state verdict (`comparable` / `incomparable` / `conflicting`) plus its
reason. All three are emitted by the code, not merely described here.

Borrowing a specification is normal practice. The code, the verifier and the
identity rules here are independent, and the deltas above are what a reviewer can
check.
