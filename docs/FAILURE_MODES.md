# Failure modes

Every row is a real input problem plus what the skill does instead of crashing or
inventing. `status` is always written; the process still exits 0 so a harness can
collect a partial deliverable.

| # | situation | detection | behaviour | what the reviewer sees |
|---|---|---|---|---|
| 1 | no parseable material at all | `discover()` returns zero documents | `status: failed`, error text, no graph | `result.json.error`, `discovery_report.json.files` |
| 2 | only one paper in the bundle | `n_documents == 1` | graph built normally | cross-paper queries return `undetermined: cross-paper answer unavailable`, `summary.n_documents: 1` |
| 3 | paragraphs without ids | `has_explicit_pids: false` | deterministic `p1..pN` | `limitations` names it, `pid_source: synthetic` |
| 4 | JATS with a broken namespace / unbound prefix | XML parse error | default namespace stripped, retry; on failure the file is skipped with a warning | `warnings[]` entry, other sources still processed |
| 5 | PDF instead of XML/JSON | extension not recognised | no text extracted; warning recorded | `status: partial`, `limitations: source has no usable paragraphs` |
| 6 | duplicate views of the same paper (index + full JSON) | ≥60 % paragraph-hash overlap | merged, explicit ids preferred over synthetic | `warnings: merged duplicate view of P2` |
| 7 | root DOI/title belongs to paper 1 only | metadata provenance tracked | applied to the first document only, never to paper 2 | `discovery_report.documents[].doi` differs per paper |
| 8 | acronym expanded two different ways | same short form, different canonicals | both nodes kept | `kept_separate` with `rule: ACRONYM_COLLISION` |
| 9 | two papers use the same sample label | instance scope in the id | two nodes, one source each | `kept_separate` with `rule: INSTANCE_ISOLATION` |
| 10 | shared material class, different specimens | class + instance nodes | class merges, instances stay separate | `kept_separate` with `rule: CLASS_VS_INSTANCE` |
| 11 | sentence has entities but no relation cue | cue regex misses | no edge | `coverage.edge_types_missing` names the gap |
| 12 | relation cue present, arguments missing/ambiguous | type compatibility fails | no edge, no guess | `undetermined` in the relevant query |
| 13 | metric appears without a number | `has_metric` needs a number+unit | no `has_metric` edge | `coverage.edge_types_missing: has_metric` |
| 14 | query returns nothing | empty traversal | `executed: true`, empty result, reason recorded | `undetermined: [{reason: "no node matched"}]` |
| 15 | quote fails re-slicing (bug or hand edit) | validator compares strings | `status: partial`, failure listed | `provenance_report.failures[]` |
| 16 | output_contract field the skill cannot map | synonym table miss | field left out of `contract` and listed | `contract_report.unmapped: [...]` |
| 17 | output directory not writable | `OSError` | run aborts, nothing fabricated | stderr + non-zero exit for that call only |
| 18 | non-ASCII console (Windows cp936) | mojibake in stdout | `stdout` forced to UTF-8; files always UTF-8 | readable digest, readable JSON |

## Escalation rule

A partial result is always better than a confident wrong one. When in doubt the
pipeline writes the gap into `uncertainty` / `undetermined` / `limitations` and
stops. It never fills a hole with a plausible value — that is precisely the
behaviour the brief penalises ("对未报告、无法判断和材料冲突明确说明").

## Recovering

```bash
python3 scripts/kg.py doctor --input /input      # what was actually detected
python3 scripts/kg.py validate --input /input --out /app/output
python3 scripts/kg.py selfcheck --out /tmp/sc    # regression against the demo case
```

## Known boundary (2026-12-03)

Relation extraction is **not general** at this revision. Measured on two frozen
human gold sets:

| Set | Rows | Recall | Candidate precision |
|---|---|---|---|
| Round 3 (development) | 74 | 12/74 = 16.2% | 9/20 (raw) |
| Round 4 (independent) | 57 | 2/57 = **3.5%** | **3/10 = 30%** |

- A 100% quote re-slice proves *location*, not *semantics*; round 4 had three
  correct locations bound to the wrong subject or aspect.
- `regulates` (20 rows) and `supports` (12 rows) in the independent set produced
  **no** correct edges; the extractor currently only handles "material — metric —
  condition" phrasing.
- Improvement over the original `kg-skill-v2` (12/74 vs 0/74 on the same set) is
  real but **not evidence of an 80-point submission**.

