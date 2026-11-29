# Merge policy

"对得齐" is the criterion most systems fail, because it has two opposite failure
modes that look identical from the output: duplicate nodes (under-merging) and
wrongly fused nodes (over-merging). This skill makes the decision structural
instead of discretionary.

## Two tiers of identity

| tier | node types | may merge across papers? | why |
|---|---|---|---|
| **concept** | Method, Metric, Material, Task, Paper, Researcher | yes, with a recorded basis | the scientific notion is genuinely shared |
| **instance** | Sample, Claim, Dataset | never | the object, specimen, dataset or assertion is local to one paper |

The tier is encoded in `ENTITY_TYPES[type]["scope"]`. The node id for an instance
type is computed from `(canonical, source_id)`, so two papers writing `sample S1`
**cannot** collide even if the extractor is naive. The safety is structural, not
a heuristic.

## Merge bases (why two mentions became one node)

| `basis` | when | recorded detail |
|---|---|---|
| `acronym_expansion` | short and long form co-occur and the initials match: `LiFePO4 (LFP)` | both surface forms |
| `formula_identity` | same stoichiometry after normalisation (`LiFePO₄` → `LiFePO4`) | normalised string |
| `controlled_vocabulary` | both forms hit the same registry entry (`EIS` / `electrochemical impedance spectroscopy`) | registry canonical |
| `exact_match` | identical canonical after case folding | the string |

Every merge is a row in `graph.json#merges` with `node_id`, `type`,
`surface_forms`, `source_ids`, `basis` and up to three evidence records. Nothing
merges silently.

## Non-merge rules (why two look-alike mentions stayed apart)

| `rule` | situation | recorded detail |
|---|---|---|
| `INSTANCE_ISOLATION` | identical surface, instance type, different papers | both source ids |
| `CLASS_VS_INSTANCE` | shared material class but per-paper sample codes | `per_paper_instances` map |
| `ACRONYM_COLLISION` | one abbreviation expands to two different concepts | both canonicals + node ids |

`kept_separate` in `graph.json` and `result.json.merge_decisions` expose these,
and the second query (`material_identity`) returns them as `do_not_merge`.

## Worked example (bundled demo)

- `LiFePO4` appears in both papers → **one** Material node, `basis:
  controlled_vocabulary` (registry maps `LFP` and `LiFePO4` to the same entry).
- `LFP-20` (paper 1) and `LFP-30` (paper 2) → **two** Sample nodes, each with one
  `source_id`, linked to the class by `instance_of`.
- A third record of type `class_vs_instance` states: the class is shared, the
  specimens are not, so capacities must not be pooled.

That last record is the answer to the brief's warning that "相同通用方法/材料术语
不代表两篇使用了相同物理样品".

## Identifier scheme

```
MAT:lifepo4           MAT:carbon            MTH:x-ray-diffraction
SMP:lfp-30-<hash>     CLM:<sentence slug>   PAPER:P1
```

Node ids are content-addressed (`PREFIX:slug`), therefore:

- adding a paper never renumbers an existing node;
- re-running produces identical ids;
- the same canonical string always lands on the same id.

`diff` proves it on real files:

```bash
python3 scripts/kg.py diff --before old/graph.json --after new/graph.json --out /tmp/x
# {"summary": {"nodes_stable": 94, "nodes_added": 85, "renumbered": 0}, "ok": true}
```

## What the policy refuses to do

- refuse to merge two samples just because the sample names look similar;
- refuse to merge two claims just because they mention the same metric;
- refuse to merge a `cited_claim` with the paper's own finding;
- refuse to reconcile conflicting numbers by averaging or picking one.

Conflicts are surfaced, not resolved. Resolution needs a human or new evidence.
