# Evidence model

The brief's hardest requirement is "每个节点和每条边都能回到论文的具体位置和原文
片段". This document defines how that is implemented and how a reviewer can check
it in ten seconds.

## The record

Every node source and every edge carries the same four fields:

```json
{
  "source_id": "P2",
  "paragraph_id": "S2P41",
  "char_start": 118,
  "char_end": 176,
  "quote": "the LFP-30 sample delivers a higher capacity than LFP-20"
}
```

The invariant is exactly one line of code:

```python
document[source_id].paragraphs[paragraph_id].text[char_start:char_end] == quote
```

`provenance_report.json` evaluates it for every reference and publishes
`checked`, `verified`, `failed`, `verified_pct` and up to 50 failures. On the
bundled demo case the report reads `582/582, 100.0%`.

## Why quotes cannot be hallucinated

Quotes are **sliced**, never generated:

1. The extractor finds a mention and records integer offsets into the paragraph.
2. The graph builder writes `quote = paragraph_text[start:end]`.
3. Nothing downstream rewrites a quote; truncation shrinks `char_end` so the
   slice stays exact instead of appending an ellipsis.
4. The validator re-slices and compares.

A model that adds a sentence by hand cannot pass step 4. That is the point.

## Location semantics

| locator | meaning | allowed? |
|---|---|---|
| `paragraph_id` | organizer's JATS paragraph id | yes — the only true location |
| `__metadata__` | title/authors paragraph derived from the manifest | yes, marked `pid_source: derived` |
| `p1..pN` | synthesised ids when the source has none | yes, and flagged in `limitations` |
| PDF page number | not present in the bundle | **never** — a self-made page is not an original page |

## Evidence strength

| value | rule | how a reviewer should read it |
|---|---|---|
| `direct` | both arguments and the cue inside one clause, gap ≤ 90 chars | safe to quote as a finding |
| `supported` | same sentence, wider gap | correct but read the sentence |
| `candidate` | reserved for the optional recall mode; never asserted, never counted | not a fact |

Cross-paper `contradicts` edges are `supported` and additionally carry
`counter_evidence` with its own `source_id`, `paragraph_id`, offsets and quote —
the validator checks both sides.

## Attribution

`sentence carries a citation cue` (`et al.`, `has been reported`, `previous
studies`, `according to`) → the resulting edge gets `attribution: cited_claim`.

Why it matters: "previous studies report 160 mAh g⁻¹" is **not** this paper's
measurement. Merging the two, or quoting the cited number as the paper's own
result, is one of the failure modes the brief explicitly penalises
("没有把共现、综述转述或推测当成直接证据").

## What is deliberately not treated as evidence

- two entities in the same paragraph but different sentences;
- an entity in the abstract and a value in the conclusion;
- the same method name in two papers (implies nothing about instruments);
- figure pixels, supplementary attachments, clinical or experimental raw data —
  the bundle does not contain them, so nothing is inferred from them;
- in-source conflicts that the authors themselves flag: these are preserved in
  `uncertainty`, not resolved by the pipeline.

## Reviewer's ten-second check

```bash
python3 scripts/kg.py validate --input examples/case_demo --out /tmp/kg-out
# {"ok": true, "quotes": {"checked": 582, "verified": 582, "verified_pct": 100.0}}
```

Then pick any `edge_id` from `edges.csv` and run
`python3 scripts/kg.py query --graph /tmp/kg-out/graph.json --out /tmp/kg-out`
with `{"kind": "evidence_for", "edge_id": "E:uses:..."}` to see the sentence the
edge came from.

## Attribution (unified enum)

Every edge and claim carries `attribution` ∈ {`authors_own`, `cited_other`, `unknown`, `metadata`}
plus an `attribution_basis`:

| basis | meaning |
|---|---|
| `explicit_own` | the sentence says we / our / this work / here we |
| `explicit_citation` | the sentence says et al. / and co-workers / according to / has been reported |
| `previous_sentence_anaphora` | no cue here, but the previous sentence introduced other work and this one opens with "the resulting / they / such"; the inherited sentence is stored in `attribution_source` |
| `metadata` | authors and titles from the metadata paragraph |
| `unresolved` | no usable cue: the value is `unknown`, never defaulted to the authors |

Inheritance stops at one sentence and never crosses a paragraph, and any own-voice cue cancels it.
