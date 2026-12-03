# Literature knowledge graph

Case: `case-demo-lfp`

## Corpus

| source_id | role | title | DOI | paragraphs |
|---|---|---|---|---|
| P1 | primary | Cost effective synthesis of LiFePO4 cathodes using iron metal precursor | 10.1039/d6ra07431f | 45 |
| P2 | secondary | Ionic-liquid-derived fluorine-containing carbon surface engineering of LiFePO4 for enhanced electrochemical performance | 10.1039/d6ra08907k | 52 |

## Graph size

- nodes: **203**  edges: **80**
- nodes by type: Claim=52, Material=36, Method=21, Metric=22, Paper=2, Researcher=18, Sample=46, Task=6
- edges by type: authored_by=18, compares_with=1, has_metric=11, instance_of=32, supports=5, uses=13
- edges by evidence strength: direct=68, supported=12

## Most connected nodes

| node | type | degree | papers |
|---|---|---|---|
| LiFePO4 | Material | 31 | P1, P2 |
| carbon | Material | 14 | P1, P2 |
| P1 | Paper | 9 | P1 |
| P2 | Paper | 9 | P2 |
| capacity | Metric | 5 | P1, P2 |
| discharge capacity | Metric | 4 | P1, P2 |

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
| compares_with | lfp-30 | lfp-20 | supported | P2 | S2P29 |
| has_metric | LiFePO4 | capacity | direct | P1 | S1P31 |
| has_metric | LiFePO4 | capacity | direct | P1 | S1P44 |
| has_metric | LiFePO4 | capacity | supported | P2 | S2P41 |
| has_metric | LiFePO4 | discharge capacity | supported | P2 | S2P41 |
| has_metric | LiFePO4 | discharge capacity | direct | P2 | S2P50 |
| has_metric | LiFePO4 | electronic conductivity | supported | P1 | S1P33 |
| has_metric | LiFePO4 | specific capacity | supported | P1 | S1P13 |
| has_metric | lfp-10 sample | capacity | supported | P1 | S1P33 |
| has_metric | lfp-30 | discharge capacity | supported | P2 | S2P41 |
| has_metric | lfp-30 | discharge capacity | direct | P2 | S2P50 |
| has_metric | si@n-doped carbon | capacity | direct | P2 | S2P5 |
| instance_of | [bmim][pf6]-derived carbon | carbon | direct | P2 | S2P41 |
| instance_of | [bmim][pf6]-modified lfp | LiFePO4 | direct | P2 | S2P29 |
| instance_of | [bmim][pf6]-modified lifepo4 | LiFePO4 | direct | P2 | S2P38 |
| instance_of | carbon-coated lfp | LiFePO4 | direct | P1 | S1P5 |
| instance_of | fluorine-containing carbon | carbon | direct | P2 | S2P3 |
| instance_of | heteroatom-doped carbon | carbon | direct | P2 | S2P3 |
| instance_of | heteroatom-engineered carbon | carbon | direct | P2 | S2P6 |
| instance_of | high-performance lfp | LiFePO4 | direct | P1 | S1P44 |
| instance_of | ionic-liquid-derived carbon | carbon | direct | P2 | S2P46 |
| instance_of | ionic-liquid-derived carbon-coated life… | LiFePO4 | direct | P2 | S2P48 |

_40 further edges are in edges.csv / graph.json._

## Merge decisions

| node | type | basis | sources |
|---|---|---|---|
| MAT:binder | Material | exact_match | P1, P2 |
| MAT:carbon | Material | exact_match | P1, P2 |
| MAT:cathode-material | Material | exact_match | P1, P2 |
| MAT:composite | Material | exact_match | P1, P2 |
| MAT:electrolyte | Material | exact_match | P1, P2 |
| MAT:fepo4 | Material | formula_identity | P1, P2 |
| MAT:li3po4 | Material | formula_identity | P1, P2 |
| MAT:lifepo4 | Material | formula_identity | P1, P2 |
| MAT:lipf6 | Material | formula_identity | P1, P2 |
| MAT:membrane | Material | exact_match | P1, P2 |
| MAT:nmp | Material | exact_match | P1, P2 |
| MAT:phosphate | Material | exact_match | P1, P2 |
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
