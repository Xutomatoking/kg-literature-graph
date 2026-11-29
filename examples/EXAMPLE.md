# Minimal call and illustrative output

> The numbers below come from the bundled demo fixture (`examples/case_demo`,
> two real CC BY papers). They are an **illustration of the interface**, not a
> result on an official evaluation case.

## The call

```bash
python3 scripts/kg.py run --input examples/case_demo --out /tmp/kg-out
```

One command: discover → extract → align → query → validate → result.

```
{
  "ok": true,
  "status": "success",
  "case_id": "case-demo-lfp",
  "counts": {"n_documents": 2, "n_nodes": 179, "n_edges": 127, "n_queries_executed": 3},
  "provenance": {"checked": 662, "verified": 662, "verified_pct": 100.0},
  "merge": {"merged": 46, "kept_separate": 2},
  "coverage_gaps": {"node_types_missing": [], "edge_types_missing": ["contradicts"]}
}
```

## What one node looks like

```json
{
  "id": "MAT:lifepo4",
  "type": "Material",
  "canonical": "LiFePO4",
  "scope": "concept",
  "surface_forms": ["LiFePO4", "LFP"],
  "source_ids": ["P1", "P2"],
  "sources": [
    {
      "source_id": "P1",
      "paragraph_id": "S1P3",
      "section": "1 Introduction",
      "char_start": 412,
      "char_end": 419,
      "quote": "LiFePO4"
    }
  ]
}
```

## What one edge looks like

```json
{
  "id": "E:uses:3f9a1c2b",
  "type": "uses",
  "subject_id": "MAT:lifepo4",
  "object_id": "MTH:x-ray-diffraction",
  "source_id": "P1",
  "paragraph_id": "S1P20",
  "char_start": 96,
  "char_end": 158,
  "quote": "the phase purity of the samples was examined by X-ray diffraction",
  "evidence_strength": "direct",
  "attribution": "author_claim",
  "condition": null,
  "polarity": "positive"
}
```

## What one query returns

```json
{
  "query_id": "Q1",
  "kind": "shared_methods",
  "question": "两篇论文共享哪些方法，各自证据在哪？",
  "executed": true,
  "result": {
    "n_shared_methods": 9,
    "shared_methods": [
      {
        "method": "X-ray diffraction",
        "node_id": "MTH:x-ray-diffraction",
        "papers": ["P1", "P2"],
        "merge_basis": "acronym_expansion",
        "evidence": [
          {"source_id": "P1", "paragraph_id": "S1P20", "quote": "examined by X-ray diffraction"},
          {"source_id": "P2", "paragraph_id": "S2P28", "quote": "XRD patterns were collected"}
        ]
      }
    ]
  },
  "evidence": [ ... ],
  "undetermined": [],
  "limitations": ["shared method vocabulary is not evidence that the two papers used identical instruments"]
}
```

## What "回得去" means in practice

```bash
python3 scripts/kg.py validate --input examples/case_demo --out /tmp/kg-out
# {"ok": true, "quotes": {"checked": 662, "verified": 662, "failed": 0, "verified_pct": 100.0}}
```

Every quote in the graph is re-sliced from its paragraph and compared byte for
byte. A hand-written citation that does not exist fails this check.

## Adding the case's own questions

```bash
python3 scripts/kg.py query --graph /tmp/kg-out/graph.json --out /tmp/kg-out \
        --query-file my_questions.json
```

`my_questions.json`:

```json
[{"id": "C1", "kind": "entity", "text": "capacity retention",
  "question": "两篇论文是否都报告了容量保持率？"}]
```

Then write `answer.md` citing only ids that appear in `graph.json`.

