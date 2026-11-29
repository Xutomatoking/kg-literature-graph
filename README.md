# literature-knowledge-graph

A runnable, deterministic skill that turns a bundle of research papers into a
**queryable knowledge graph whose every node and edge carries a paragraph-level
quote**. Built for the Bohrium Product Arena "文献知识图谱构建" track, usable by
any agent that can run a shell command.

- Python 3.8+, standard library only, no network, no GPU.
- Two papers → graph in ~1–3 s.
- Deterministic: same input, byte-identical output.
- 100 % of quotes machine-verified against the source paragraph.

## Quick start

```bash
python3 scripts/kg.py run --input examples/case_demo --out /tmp/kg-out
```

Then open `graph.md` (one screen), `queries.json` (three executed queries with
evidence) and `provenance_report.json` (quote verification).

```bash
python3 scripts/kg.py selfcheck --out /tmp/kg-selfcheck   # 7 regression checks
```

## Why this design

| requirement in the brief | mechanism here |
|---|---|
| 抽得准 — entities really occur in the paper | gazetteer + validated chemical formulas + validated acronym expansions; mentions store surface form and offsets |
| 连得对 — relation type, direction and conditions match the text | cue-and-argument pairing inside one sentence, type compatibility decides direction, condition phrase carried on the edge |
| 对得齐 — aliases merged, distinct objects kept apart | two-tier identity: concept nodes merge with a recorded basis, instance nodes are paper-scoped by construction |
| 查得到、回得去 — queries work and every element is traceable | three executed queries + `provenance_report.json` re-slicing every quote |
| 增量更新 — new paper keeps existing ids | content-addressed node ids + `update_log.json` proving 0 renumbering |

## Output map

`result.json` is the scored artifact; everything else is supporting evidence.

```
result.json            case_id, status, summary, queries, evidence, uncertainty, change_log, contract fields
graph.json             nodes / edges / merges / kept_separate / policy / stats
nodes.jsonl edges.jsonl edges.csv graph.graphml graph.md
queries.json           executed queries with results, evidence, undetermined
provenance_report.json quotes checked vs verified, coverage, failures
coverage_report.json   entity and relation type coverage
discovery_report.json  input files and how each paper was identified
contract_report.json   output_contract fields mapped / unmapped
run.log                run trace
```

## Repository layout

```
SKILL.md                 what an agent reads first
README.md                this file
docs/ONTOLOGY.md         entity and relation types, decision rules
docs/EVIDENCE.md         provenance model, evidence strength, attribution
docs/MERGE_POLICY.md     concept vs instance, merge bases, non-merge rules
docs/QUERY_GUIDE.md      built-in queries and the custom query format
docs/FAILURE_MODES.md    what happens when the input is broken
docs/BENCHMARK.md        how to measure the gain over a baseline agent
schema/*.json            machine-readable contracts for nodes, edges, results, queries
examples/case_demo/      real two-paper fixture (CC BY, DOIs in the manifest)
examples/EXAMPLE.md      minimal call and illustrative output
scripts/kg.py            CLI entry point
scripts/kgcore/          loader, extractor, aligner, query engine, validator
GITHUB_URL.txt           public repository link
```

## Scope and known limits

- Relation recall is bounded by an explicit cue lexicon; a relation stated without
  an in-sentence cue stays unasserted rather than guessed.
- Figure/table content is used only through captions; pixel data and
  supplementary files are out of scope.
- Sample identity comes from surface wording; a paper that silently renames a
  sample keeps it as a separate instance (conservative by design).
- The graph is built from the supplied text. It does not fetch the original PDF
  and never invents page numbers.

## Licence

MIT. The bundled demo papers are open access (CC BY); their DOIs, authors and
licences are recorded in `examples/case_demo/corpus-manifest.json`.
