# Ontology

Everything the graph can say is defined here. A node type or relation type that
is not in this file does not exist in the output.

## Node types

`scope` decides identity behaviour: **concept** nodes may merge across papers,
**instance** nodes never do (see `MERGE_POLICY.md`).

| type | prefix | scope | zh | accepted when | example canonical |
|---|---|---|---|---|---|
| `Researcher` | `RES` | concept | 研究者 | author of the paper (from metadata), or a cited author | `achraf sadid` |
| `Paper` | `PAPER` | concept | 论文 | one per source in the corpus manifest | `P1` |
| `Material` | `MAT` | concept | 材料 | gazetteer noun, or a formula that parses as real element symbols **with at least one stoichiometric digit** | `LiFePO4`, `carbon` |
| `Sample` | `SMP` | instance | 样品/实例 | sample code or qualified sample phrase (`LFP-30`, `pristine LFP`, `coated LFP`) | `lfp-30` |
| `Method` | `MTH` | concept | 方法 | characterisation/synthesis technique in the method registry | `X-ray diffraction` |
| `Task` | `TSK` | concept | 任务 | activity the paper performs (`synthesis`, `cycling test`) | `synthesis` |
| `Metric` | `MET` | concept | 指标 | measured quantity in the metric registry | `capacity retention` |
| `Claim` | `CLM` | instance | 结论 | a full sentence carrying a conclusion cue (`we show`, `indicating that`, `consistent with`, …) | the sentence itself |
| `Dataset` | `DAT` | instance | 数据集 | reserved; emitted only when the material names a dataset explicitly | — |

### Deliberate rejections

| rejected string | why |
|---|---|
| `SI`, `CO`, `CV`, `OH` | parse as element sequences but carry no stoichiometry — they are abbreviations, not compounds |
| `the relative contributions of the constant current` | acronym expansion whose initials do not match `CC` |
| `ID/IG` | ratio, not a composite material (both sides ≤ 2 characters) |
| `FePO` | formula truncated by a previous normalisation bug; identity requires the full stoichiometry `FePO4` |

An entity mention also stores `surface` (exact text), `char_start`, `char_end`,
`paragraph_id`, `section`. The same node keeps up to eight `sources` entries, one
per distinct mention.

## Relation types

Direction is always `subject -> object` as written in `edges.jsonl`.

| type | zh | subject types | object types | accepted cue (must sit between the two arguments, same sentence) | example |
|---|---|---|---|---|---|
| `uses` | 使用 | Sample, Material, Task | Method | `using`, `by`, `via`, `through`, `characterized by`, `prepared by` | `LFP -> X-ray diffraction` |
| `has_metric` | 指标取值 | Sample, Material, Task | Metric | `exhibited`, `showed`, `delivered`, `achieved`, `reached`, `retained`, **plus a number+unit in the sentence** | `LFP -> capacity` |
| `outperforms` | 优于 | Sample, Material | Sample, Material | `higher than`, `better than`, `outperform`, `superior to`, or a comparative word within 40 chars of `than` | `lfp-30 -> lfp-20` |
| `compares_with` | 比较 | Sample, Material | Sample, Material | `compared with/to`, `versus`, `vs.`, `relative to` | `lfp-30 -> LiFePO4` |
| `supports` | 支持 | Metric, Method | Claim | `indicating`, `suggesting`, `confirming`, `consistent with`, `attributed to` | `capacity -> <claim>` |
| `contradicts` | 矛盾 | Claim | Claim | cross-paper only: shared metric, opposite polarity, contrast cue in at least one claim | see `MERGE_POLICY.md` |
| `instance_of` | 实例属于 | Sample | Material | the sample's own wording contains the material form | `lfp-30 -> LiFePO4` |
| `associated_with` | 相关 | Sample, Material, Metric, Task | 同左（对称） | `was associated with`, `correlated with` | `gene X -> outcome Y` |
| `regulates` | 调控 | Sample, Material, Method | Sample, Material, Metric | `regulates`, `upregulates`, `inhibits`, `activates`, `knockdown of` | `protein X -> gene Y` |
| `interacts_with` | 相互作用 | Sample, Material | Sample, Material | `interacts with`, `binds to`, `targets` | `protein A -> protein B` |

**领域线索包**：电池、生物医学、通用三套。路由按标记词命中数自动选择（阈值 3），只影响**加入哪套线索**，不改变任何证据规则。当前状态记录在 `result.json` 的 `domain` 字段；命中不足时 `low_confidence: true`，提示"本领域支持有限"，但不删边、不降标准。
| `authored_by` | 撰写 | Researcher | Paper | metadata paragraph | `achraf sadid -> P2` |

### Edge attributes

| field | meaning |
|---|---|
| `evidence_strength` | `direct` (arguments ≤ 90 chars apart), `supported` (same sentence, wider), `candidate` (reserved; never asserted) |
| `attribution` | `author_claim` (the paper's own statement), `cited_claim` (attributed to other work), `metadata` (authorship) |
| `polarity` | `positive` / `negative`, from the comparative wording between the arguments |
| `condition` | explicit test condition phrase in the sentence (`at 1C`, `under 0 °C`), else `null` |
| `confidence` | cue weight × distance factor; used for ranking, not for filtering |
| `derivation` | present on derived edges (`cross_paper_polarity_conflict`) |
| `counter_evidence` | second quotation, present only on cross-paper `contradicts` |

## Rules that are not negotiable

1. No cue inside the same sentence → no edge. Co-occurrence is not evidence.
2. `cited_claim` edges never count as the paper's own finding.
3. A relation between two identical canonical nodes is dropped (self-loop).
4. One subject per `(relation, object, paragraph)`: the most specific type wins,
   `Sample` before `Material` before `Task`.
5. Values are never summed, averaged or transferred between papers.
