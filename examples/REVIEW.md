# Honest review of the bundled demo run

This is a self-critique of `examples/case_demo` (two CC BY papers on LiFePO4).
It exists because a graph that only advertises its strengths is not verifiable.
Every claim below can be checked against the committed output.

> The demo is a development fixture. It is **not** a result on an official
> evaluation case, and its numbers must never be presented as a score.

## What the run got right

- **Provenance is exact.** 671 references, all re-sliced and compared: 100 %.
  No quote was written by hand; truncation shrinks the span instead of appending
  "…", so equality survives.
- **Identity decisions are structural.** `LiFePO4` merges across the two papers
  as a material *class*; `LFP-20` (paper 1) and `LFP-30` (paper 2) stay as
  separate *sample* nodes, each with one `source_id`. No instance node spans two
  papers — enforced by the id scheme, then checked.
- **Rubric-relevant entity types are covered**: Researcher, Paper, Material,
  Sample, Method, Task, Metric, Claim.
- **Re-running is byte-identical** (`selfcheck` → `deterministic_graph: true`).

## What it got wrong, and why

| # | problem | example | cause | impact |
|---|---|---|---|---|
| 1 | relation recall is low | 13 `measures` edges from 74 metric mentions (about 75 % precision on a spot check) | `measures` needs a connective; a number-only fallback was added, trading precision for recall | queries about reported values are thinner than the papers allow |
| 2 | subject attachment is sometimes wrong | an edge whose subject is the generic `carbon` instead of the sample | nearest-compatible-argument heuristic, no dependency parse | a reviewer who opens that edge sees a true sentence but a weak subject |
| 3 | `instance_of` is over-produced | 83 edges, several from sample codes that merely look alike | `sample code → material` linking fires whenever the material string occurs in the sample string | inflated edge count; some pairs are associations, not stated facts |
| 4 | no `contradicts` edge on this corpus | `contradicts` absent from `edges_by_type` | needs a shared metric, opposite polarity **and** a contrast cue; these two papers never disagree explicitly | reported honestly as `edge_types_missing: ["contradicts"]`, not fabricated |
| 5 | tables are under-used | capacity values that live only in a table cell are not captured | only captions are read; cell text is skipped | some numbers never enter the graph |
| 6 | formula noise survives at the edges | `CF2`, `CH3COO` appear as Material | chemically valid parse, but they are fragments of a larger species | minor precision loss in the material list |

## What this means for a reviewer

Rows 1 and 3 are the honest weak points: **recall is bounded by the cue lexicon,
and one relation type (`instance_of`) is deliberately over-eager.** Both are
visible in `coverage_report.json` and `edges.csv`, so they can be audited rather
than discovered by surprise.

Row 4 is the behaviour we want: when the corpus does not contain a contradiction,
the skill says so instead of inventing one.

## What would fix them

1. widen `measures` to accept a metric followed by a value within the same
   clause, without requiring the verb (recall ↑, precision risk ↑ — needs a
   sampled precision check first);
2. restrict `instance_of` to sample strings that literally contain the material
   form as a token, not a substring;
3. add table-cell text as a low-strength evidence channel, clearly labelled
   (`locator_kind: table_cell`).

None of these is implemented in the committed version. They are listed so the
next iteration has a concrete starting point, and so nobody mistakes the current
output for the ceiling.
