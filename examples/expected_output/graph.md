# Literature knowledge graph

Case: `case-demo-lfp`

## Corpus

| source_id | role | title | DOI | paragraphs |
|---|---|---|---|---|
| P1 | primary | Cost effective synthesis of LiFePO4 cathodes using iron metal precursor | 10.1039/d6ra07431f | 45 |
| P2 | secondary | Ionic-liquid-derived fluorine-containing carbon surface engineering of LiFePO4 for enhanced electrochemical performance | 10.1039/d6ra08907k | 52 |

## Graph size

- nodes: **214**  edges: **63**
- nodes by type: Claim=52, Material=47, Method=21, Metric=22, Paper=2, Researcher=18, Sample=46, Task=6
- edges by type: authored_by=18, compares_with=1, has_metric=9, instance_of=17, supports=6, uses=12
- edges by evidence strength: direct=52, supported=11

## Most connected nodes

| node | type | degree | papers |
|---|---|---|---|
| LiFePO4 | Material | 22 | P1, P2 |
| P1 | Paper | 9 | P1 |
| P2 | Paper | 9 | P2 |
| carbon | Material | 5 | P1, P2 |
| capacity | Metric | 5 | P1, P2 |
| lfp-30 | Sample | 4 | P2 |

## Edges (first 40)

| type | subject | object | evidence | source | paragraph |
|---|---|---|---|---|---|
| authored_by | achraf sadid | P2 | direct | P2 | __metadata__ |
| authored_by | amina amarray | P2 | direct | P2 | __metadata__ |
| authored_by | ayush morchhale | P1 | direct | P1 | __metadata__ |
| authored_by | christian b. fischer | P2 | direct | P2 | __metadata__ |
| authored_by | gongshin qi | P1 | direct | P1 | __metadata__ |
| authored_by | hiba el fallah | P2 | direct | P2 | __metadata__ |
| authored_by | ikram bouaakil | P2 | direct | P2 | __metadata__ |
| authored_by | jones alami | P2 | direct | P2 | __metadata__ |
| authored_by | jung-hyun kim | P1 | direct | P1 | __metadata__ |
| authored_by | lakshmi surag singavarapu | P1 | direct | P1 | __metadata__ |
| authored_by | lei wang | P1 | direct | P1 | __metadata__ |
| authored_by | maria brzhezinskaya | P2 | direct | P2 | __metadata__ |
| authored_by | md faiyaz jamil | P1 | direct | P1 | __metadata__ |
| authored_by | mengyuan chen | P1 | direct | P1 | __metadata__ |
| authored_by | mohamed aqil | P2 | direct | P2 | __metadata__ |
| authored_by | mouad dahbi | P2 | direct | P2 | __metadata__ |
| authored_by | xiaosong huang | P1 | direct | P1 | __metadata__ |
| authored_by | zhenghuan tang | P1 | direct | P1 | __metadata__ |
| compares_with | lfp-30 | lfp-20 | supported | P2 | p29 |
| has_metric | LiFePO4 | capacity | direct | P1 | p31 |
| has_metric | LiFePO4 | capacity | supported | P2 | p41 |
| has_metric | LiFePO4 | capacity | direct | P1 | p44 |
| has_metric | LiFePO4 | electronic conductivity | supported | P1 | p33 |
| has_metric | LiFePO4 | specific capacity | supported | P1 | p13 |
| has_metric | lfp-10 sample | capacity | supported | P1 | p33 |
| has_metric | lfp-30 | discharge capacity | supported | P2 | p41 |
| has_metric | lfp-30 | discharge capacity | direct | P2 | p50 |
| has_metric | si@n-doped carbon | capacity | direct | P2 | p5 |
| instance_of | [bmim][pf6]-modified lifepo4 | LiFePO4 | direct | P2 | p38 |
| instance_of | heteroatom-engineered carbon | carbon | direct | P2 | p6 |
| instance_of | ionic-liquid-derived carbon | carbon | direct | P2 | p47 |
| instance_of | ionic-liquid-derived carbon-coated life… | LiFePO4 | direct | P2 | tab2 |
| instance_of | ionic-liquid-derived lifepo4 | LiFePO4 | direct | P2 | p49 |
| instance_of | lfp-0 | LiFePO4 | direct | P1 | p11 |
| instance_of | lfp-10 | LiFePO4 | direct | P1 | p11 |
| instance_of | lfp-20 | LiFePO4 | direct | P2 | p11 |
| instance_of | lfp-30 | LiFePO4 | direct | P2 | p11 |
| instance_of | lfp-4 | LiFePO4 | direct | P1 | p11 |
| instance_of | lfp-7 | LiFePO4 | direct | P1 | p11 |
| instance_of | nitrogen-doped carbon | carbon | direct | P2 | p5 |

_23 further edges are in edges.csv / graph.json._

## Merge decisions

| node | type | basis | sources |
|---|---|---|---|
| MAT:binder | Material | exact_match | P1, P2 |
| MAT:c6h8o7 | Material | formula_identity | P1, P2 |
| MAT:carbon | Material | exact_match | P1, P2 |
| MAT:cathode-material | Material | exact_match | P1, P2 |
| MAT:composite | Material | exact_match | P1, P2 |
| MAT:electrolyte | Material | exact_match | P1, P2 |
| MAT:fepo4 | Material | formula_identity | P1, P2 |
| MAT:h2o | Material | formula_identity | P1, P2 |
| MAT:h2o2 | Material | formula_identity | P1, P2 |
| MAT:h3po4 | Material | formula_identity | P1, P2 |
| MAT:li3po4 | Material | formula_identity | P1, P2 |
| MAT:lif | Material | exact_match | P1, P2 |
| MAT:lifepo4 | Material | formula_identity | P1, P2 |
| MAT:lipf6 | Material | formula_identity | P1, P2 |
| MAT:membrane | Material | exact_match | P1, P2 |
| MAT:nh4oh | Material | formula_identity | P1, P2 |
| MAT:nmp | Material | exact_match | P1, P2 |
| MAT:phosphate | Material | exact_match | P1, P2 |
| MAT:po4 | Material | formula_identity | P1, P2 |
| MAT:po43 | Material | formula_identity | P1, P2 |
| MAT:pvdf | Material | exact_match | P1, P2 |
| MAT:separator | Material | exact_match | P1, P2 |
| MET:capacity | Metric | controlled_vocabulary | P1, P2 |
| MET:capacity-retention | Metric | controlled_vocabulary | P1, P2 |
| MET:coulombic-efficiency | Metric | controlled_vocabulary | P1, P2 |
| MET:cycling-stability | Metric | controlled_vocabulary | P1, P2 |
| MET:discharge-capacity | Metric | controlled_vocabulary | P1, P2 |
| MET:electronic-conductivity | Metric | controlled_vocabulary | P1, P2 |
| MET:energy-density | Metric | controlled_vocabulary | P1, P2 |
| MET:impedance | Metric | controlled_vocabulary | P1, P2 |
| MET:polarization | Metric | controlled_vocabulary | P1, P2 |
| MET:purity | Metric | controlled_vocabulary | P1, P2 |
| MET:rate-capability | Metric | controlled_vocabulary | P1, P2 |
| MET:specific-capacity | Metric | controlled_vocabulary | P1, P2 |
| MET:surface-area | Metric | controlled_vocabulary | P1, P2 |
| MET:yield | Metric | controlled_vocabulary | P1, P2 |
| MTH:calcination | Method | controlled_vocabulary | P1, P2 |
| MTH:cyclic-voltammetry | Method | acronym_expansion | P1, P2 |
| MTH:electrochemical-impedance-spectroscopy | Method | acronym_expansion | P1, P2 |
| MTH:energy-dispersive-x-ray-spectroscopy | Method | controlled_vocabulary | P1, P2 |
| MTH:hydrothermal-synthesis | Method | controlled_vocabulary | P1, P2 |
| MTH:rietveld-refinement | Method | controlled_vocabulary | P1, P2 |
| MTH:scanning-electron-microscopy | Method | acronym_expansion | P1, P2 |
| MTH:thermogravimetric-analysis | Method | controlled_vocabulary | P1, P2 |
| MTH:x-ray-diffraction | Method | acronym_expansion | P1, P2 |
| TSK:characterization | Task | controlled_vocabulary | P1, P2 |
| TSK:synthesis | Task | controlled_vocabulary | P1, P2 |

## Deliberately NOT merged

| rule | surface | reason |
|---|---|---|
| CLASS_VS_INSTANCE | carbon | the material class is shared, but each paper's sample codes describe different physical specimens; measurements and conditions stay per paper |
| CLASS_VS_INSTANCE | LiFePO4 | the material class is shared, but each paper's sample codes describe different physical specimens; measurements and conditions stay per paper |
