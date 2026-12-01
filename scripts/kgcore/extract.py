"""Entity extraction: rule-based, offline, deterministic, precision-first.

This module deliberately rejects more than it accepts. Two guards matter:

* A chemical formula is only a Material if it parses as a sequence of real
  element symbols and contains at least one stoichiometric digit, so "SI", "CO"
  and "CV" never become materials.
* An acronym expansion is only accepted when its initials actually match the
  abbreviation AND the long form resolves to a known registry entry, so
  "... constant current (CC)" never becomes a 12-word material node.

Every mention stores paragraph id, character offsets and the exact surface
string; quotes are later *sliced* from the paragraph, never written by hand.
"""

from __future__ import annotations

import re

from .util import find_spans, norm_space, split_sentences

ENTITY_TYPES = {
    "Researcher": {"prefix": "RES", "scope": "concept", "zh": "研究者"},
    "Material": {"prefix": "MAT", "scope": "concept", "zh": "材料"},
    "Sample": {"prefix": "SMP", "scope": "instance", "zh": "样品/实例"},
    "Method": {"prefix": "MTH", "scope": "concept", "zh": "方法"},
    "Task": {"prefix": "TSK", "scope": "concept", "zh": "任务"},
    "Metric": {"prefix": "MET", "scope": "concept", "zh": "指标"},
    "Claim": {"prefix": "CLM", "scope": "instance", "zh": "结论"},
    "Dataset": {"prefix": "DAT", "scope": "instance", "zh": "数据集"},
    "Paper": {"prefix": "PAPER", "scope": "concept", "zh": "论文"},
}

METHODS = {
    "xrd": "X-ray diffraction", "x-ray diffraction": "X-ray diffraction",
    "sem": "scanning electron microscopy", "scanning electron microscopy": "scanning electron microscopy",
    "tem": "transmission electron microscopy", "transmission electron microscopy": "transmission electron microscopy",
    "hrtem": "high-resolution TEM", "stem": "scanning TEM",
    "eds": "energy-dispersive X-ray spectroscopy", "edx": "energy-dispersive X-ray spectroscopy",
    "xps": "X-ray photoelectron spectroscopy", "x-ray photoelectron spectroscopy": "X-ray photoelectron spectroscopy",
    "raman": "Raman spectroscopy", "raman spectroscopy": "Raman spectroscopy",
    "ftir": "FTIR spectroscopy", "nmr": "nuclear magnetic resonance",
    "eis": "electrochemical impedance spectroscopy",
    "electrochemical impedance spectroscopy": "electrochemical impedance spectroscopy",
    "cv": "cyclic voltammetry", "cyclic voltammetry": "cyclic voltammetry",
    "gcd": "galvanostatic charge-discharge", "galvanostatic charge-discharge": "galvanostatic charge-discharge",
    "dft": "density functional theory", "density functional theory": "density functional theory",
    "md": "molecular dynamics", "molecular dynamics": "molecular dynamics",
    "bet": "BET surface-area analysis", "tga": "thermogravimetric analysis",
    "dsc": "differential scanning calorimetry", "icp": "ICP elemental analysis",
    "xanes": "XANES", "exafs": "EXAFS", "rietveld refinement": "Rietveld refinement",
    "neutron diffraction": "neutron diffraction", "sol-gel": "sol-gel synthesis",
    "hydrothermal": "hydrothermal synthesis", "co-precipitation": "co-precipitation",
    "ball milling": "ball milling", "spray drying": "spray drying",
    "calcination": "calcination", "annealing": "annealing",
    "spin coating": "spin coating", "electrospinning": "electrospinning",
    "atomic layer deposition": "atomic layer deposition", "cvd": "chemical vapour deposition",
    "pvd": "physical vapour deposition", "sputtering": "magnetron sputtering",
    "afm": "atomic force microscopy", "stm": "scanning tunnelling microscopy",
    "pl": "photoluminescence spectroscopy", "uv-vis": "UV-vis spectroscopy",
    "hplc": "HPLC", "gc-ms": "GC-MS", "lc-ms": "LC-MS",
    "pcr": "PCR", "qpcr": "qPCR", "elisa": "ELISA",
    "western blot": "Western blot", "flow cytometry": "flow cytometry",
    "cryo-em": "cryo-EM", "saxs": "SAXS", "waxs": "WAXS",
    "confocal microscopy": "confocal microscopy", "mass spectrometry": "mass spectrometry",
    # cross-domain additions: high-frequency, low-ambiguity technique names
    "pcr": "PCR", "qpcr": "qPCR", "rt-pcr": "RT-PCR", "rna-seq": "RNA sequencing",
    "whole-genome sequencing": "whole-genome sequencing", "immunohistochemistry": "immunohistochemistry",
    "immunostaining": "immunostaining", "transfection": "transfection",
    "crispr-cas9": "CRISPR-Cas9", "crispr": "CRISPR", "gene editing": "gene editing",
    "western blotting": "Western blot", "chromatography": "chromatography",
    "electrophoresis": "electrophoresis", "centrifugation": "centrifugation",
    "cell culture": "cell culture", "titration": "titration",
    "neutron scattering": "neutron scattering", "nanoindentation": "nanoindentation",
    "tensile test": "tensile test", "rheology": "rheology", "ellipsometry": "ellipsometry",
    "photolithography": "photolithography", "etching": "etching", "sintering": "sintering",
    "metagenomic sequencing": "metagenomic sequencing", "flow cytometry": "flow cytometry",
}

METRICS = {
    "specific capacity": "specific capacity", "discharge capacity": "discharge capacity",
    "charge capacity": "charge capacity", "rate capability": "rate capability",
    "cycling stability": "cycling stability", "capacity retention": "capacity retention",
    "capacity fade": "capacity fade", "coulombic efficiency": "coulombic efficiency",
    "initial coulombic efficiency": "initial coulombic efficiency",
    "energy density": "energy density", "power density": "power density",
    "ionic conductivity": "ionic conductivity", "electronic conductivity": "electronic conductivity",
    "overpotential": "overpotential", "impedance": "impedance",
    "charge-transfer resistance": "charge-transfer resistance",
    "diffusion coefficient": "diffusion coefficient", "tap density": "tap density",
    "particle size": "particle size", "d50": "D50", "surface area": "surface area",
    "band gap": "band gap", "rmse": "RMSE", "mae": "MAE", "r2": "R\u00b2",
    "accuracy": "accuracy", "precision": "precision", "recall": "recall",
    "f1": "F1 score", "auc": "AUC", "sensitivity": "sensitivity",
    "specificity": "specificity", "detection limit": "detection limit",
    "yield": "yield", "conversion": "conversion", "selectivity": "selectivity",
    "half-life": "half-life", "ic50": "IC50", "mic": "MIC",
    "zeta potential": "zeta potential", "viscosity": "viscosity",
    "young's modulus": "Young's modulus", "tensile strength": "tensile strength",
    "thermal conductivity": "thermal conductivity", "onset temperature": "onset temperature",
    "polarization": "polarization", "energy efficiency": "energy efficiency",
    "round-trip efficiency": "round-trip efficiency", "capacity": "capacity",
    # cross-domain additions
    "ec50": "EC50", "titer": "titer", "viability": "viability",
    "expression level": "expression level", "fold change": "fold change",
    "hazard ratio": "hazard ratio", "odds ratio": "odds ratio",
    "throughput": "throughput", "purity": "purity", "sensitivity": "sensitivity",
}

TASKS = {
    "synthesis": "synthesis", "characterization": "characterization",
    "electrochemical test": "electrochemical testing", "cycling test": "cycling test",
    "rate test": "rate capability test", "dft calculation": "DFT calculation",
    "molecular dynamics simulation": "MD simulation",
    "degradation analysis": "degradation analysis", "regeneration": "regeneration",
    "recycling": "recycling", "cell assembly": "cell assembly",
    "coin cell assembly": "coin cell assembly", "pouch cell assembly": "pouch cell assembly",
    "half-cell test": "half-cell test", "full-cell test": "full-cell test",
    "impedance measurement": "impedance measurement", "thermal stability test": "thermal stability test",
    "aging test": "aging test", "storage test": "storage test",
    # cross-domain additions
    "knockout": "gene knockout", "knockdown": "gene knockdown",
    "sequencing": "sequencing", "clinical trial": "clinical trial",
    "cohort study": "cohort study", "meta-analysis": "meta-analysis",
    "screening": "screening", "calibration": "calibration", "validation": "validation",
}

MATERIAL_NOUNS = {
    "cathode": "cathode material", "anode": "anode material", "electrolyte": "electrolyte",
    "separator": "separator", "binder": "binder", "composite": "composite",
    "polymer": "polymer", "carbon": "carbon", "graphite": "graphite",
    "graphene": "graphene", "carbon nanotube": "carbon nanotube",
    "metal-organic framework": "metal-organic framework", "perovskite": "perovskite",
    "alloy": "alloy", "nanoparticle": "nanoparticle", "nanowire": "nanowire",
    "thin film": "thin film", "membrane": "membrane", "hydrogel": "hydrogel",
    "ceramic": "ceramic", "silicon": "silicon", "lithium metal": "lithium metal",
    "li metal": "lithium metal", "pvdf": "PVDF", "nmp": "NMP",
    "lifepo4": "LiFePO4", "lfp": "LiFePO4", "ncm": "NCM", "nca": "NCA",
    "lco": "LiCoO2", "lmo": "LiMn2O4", "litfsi": "LiTFSI", "lipf6": "LiPF6",
    "oxide": "oxide", "sulfide": "sulfide", "phosphate": "phosphate",
    # cross-domain additions: things that are unambiguously material/biological objects
    "protein": "protein", "antibody": "antibody", "enzyme": "enzyme",
    "cell line": "cell line", "tissue": "tissue", "catalyst": "catalyst",
    "quantum dot": "quantum dot", "zeolite": "zeolite", "scaffold": "scaffold",
    "biomaterial": "biomaterial", "gene": "gene", "plasmid": "plasmid",
}

ELEMENTS = set("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu
Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd
Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn""".split())

FORMULA_TOKEN = re.compile(r"(?:[A-Z][a-z]?\d*(?:\.\d+)?)+")
COMPOSITE_RE = re.compile(r"\b[A-Z][A-Za-z0-9]{1,6}/[A-Z][A-Za-z0-9]{1,6}\b")

CLAIM_CUES = re.compile(
    r"\b(we (?:show|demonstrate|report|find|propose|present|conclude|attribute|review|summari[sz]e|discuss)|"
    r"(?:this|the present) (?:review|study|work|paper)|here we|"
    r"(?:these|our|the) (?:results|findings|data) (?:show|suggest|indicate|demonstrate|confirm)|"
    r"(?:this|it) (?:indicates?|suggests?|demonstrates?|confirms?|reveals?)|"
    r"indicating that|suggesting that|demonstrating that|confirming that|revealing that|"
    r"consistent with|attributed to|in conclusion|taken together|overall)\b", re.I)
CITED_CUES = re.compile(
    r"\b(previous(?:ly)? (?:studies|work|reports?)|has been (?:reported|shown|demonstrated)|"
    r"have been (?:reported|shown|demonstrated)|reported by|according to|et al\.|"
    r"earlier (?:studies|work)|it (?:has|was) (?:reported|shown))\b", re.I)

SAMPLE_PATTERNS = [
    re.compile(r"\b(?:pristine|as-prepared|as-synthesised|as-synthesized|modified|coated|doped|spent|commercial|recycled|regenerated)\s+([A-Z][A-Za-z0-9/\-]{1,10})\b"),
    # a specimen name must look like a code: it carries a digit or a hyphen.
    # Without that guard "Improving cathode" (a truncated gerund phrase) becomes a sample.
    re.compile(r"\b([A-Z][A-Za-z0-9]{0,9}[-\u2013][A-Za-z0-9\-]{1,8}|\d*[A-Z]{1,3}\d{1,3})\s+(?:sample|electrode|cathode|anode)\b"),
    re.compile(r"\b(?:sample|specimen)\s+([A-Z]{1,3}[-]?\d{1,3})\b"),
    # laboratory sample codes such as LFP-30 / S2-800, which carry the identity
    # that a bare material name would otherwise collapse away
    re.compile(r"\b([A-Z]{2,6}[-\u2013]\d{1,3}[A-Za-z]?)\b"),
]


def _parse_formula(text: str):
    i = 0
    n = len(text)
    elements = []
    has_digit = False
    while i < n:
        m = re.match(r"[A-Z][a-z]?", text[i:])
        if not m:
            return None
        sym = m.group(0)
        if sym not in ELEMENTS:
            return None
        elements.append(sym)
        i += len(sym)
        num = re.match(r"\d+(?:\.\d+)?", text[i:])
        if num:
            has_digit = True
            i += len(num.group(0))
    if len(elements) < 2 or not has_digit:
        return None
    # keep the stoichiometry: LiFePO4 must not collapse to LiFePO
    return text


def _initials_match(long_form: str, short: str) -> bool:
    words = [w for w in re.split(r"[\s\-]+", long_form) if w]
    letters = [c for c in short if c.isalpha()]
    idx = 0
    for letter in letters:
        while idx < len(words) and not words[idx].lower().startswith(letter.lower()):
            idx += 1
        if idx >= len(words):
            return False
        idx += 1
    return True


def _registry():
    table = {}
    for surface, canonical in METHODS.items():
        table[surface.lower()] = ("Method", canonical)
    for surface, canonical in METRICS.items():
        table[surface.lower()] = ("Metric", canonical)
    for surface, canonical in TASKS.items():
        table[surface.lower()] = ("Task", canonical)
    for surface, canonical in MATERIAL_NOUNS.items():
        table[surface.lower()] = ("Material", canonical)
    return table


REGISTRY = _registry()
TERMS_BY_LENGTH = sorted(REGISTRY.items(), key=lambda kv: -len(kv[0]))


def _alias_map(text: str):
    """short form -> (type, canonical), only for trustworthy expansions."""
    alias = {}
    for m in re.finditer(r"([A-Za-z][A-Za-z\-]*(?: [A-Za-z][A-Za-z\-]*){1,5})\s*\(([A-Z][A-Z0-9\-]{1,9})\)", text):
        long_form, short = m.group(1), m.group(2)
        if len(short) < 2 or len(long_form) > 64:
            continue
        hit = REGISTRY.get(long_form.lower().strip())
        if not hit:
            continue
        if not _initials_match(long_form, short):
            continue
        alias[short] = hit
    return alias


MATERIAL_QUANTITY = re.compile(
    r"\s*(?:content|loading|amount|fraction|ratio|percentage|wt\s*%|mass\s*fraction)", re.I)


def _material_span(text, start, end):
    """Return (start, end) for a material mention, or None when it is not one.

    Two corrections learned from reviewing real edges:
    * "carbon content" is a quantity, not the material carbon;
    * "Si@N-doped carbon" must not be truncated to "carbon";
    * "PF6" lifted out of "[BMIM][PF6]" is a fragment, not a material.
    """
    if MATERIAL_QUANTITY.match(text, end):
        return None
    if start > 0 and text[start - 1] == "[":
        return None
    new_start = start
    for _ in range(2):
        left = text[:new_start].rstrip()
        if not left or not (left[-1].isalnum() or left[-1] in "@)]"):
            break
        token_start = len(left)
        while token_start > 0 and not left[token_start - 1].isspace():
            token_start -= 1
        token = left[token_start:]
        if not ("-" in token or "@" in token or "\u2013" in token):
            break
        new_start = token_start
    return new_start, end


# 编号型专名：TpCas1 / BRCA1 / p53（后者需上下文，暂不覆盖）。
# 只在"全文出现 ≥3 次且不在词表里"时才收，避免误收 Fig/Table 这类常见词。
IDENTIFIER = re.compile(r"\b(?:[A-Z][a-z]+[A-Z][A-Za-z0-9]{0,12}|[A-Z]{2,6}\d{1,3}[A-Za-z]?)\b")
IDENT_STOPLIST = {"fig", "table", "eq", "ref", "supplementary", "min", "max"}


def collect_identifiers(documents) -> set:
    """Corpus-level proper-noun candidates that recur at least three times."""
    counts = {}
    for doc in documents:
        for para in doc.get("paragraphs", []):
            for match in IDENTIFIER.finditer(para["text"]):
                token = match.group(0)
                counts[token] = counts.get(token, 0) + 1
    keep = set()
    for token, count in counts.items():
        low = token.lower()
        if count < 3 or low in IDENT_STOPLIST or low in REGISTRY:
            continue
        keep.add(token)
    return keep


def extract_document(doc: dict, identifiers=None) -> list:
    mentions = []
    occupied = {}
    alias = {}
    for para in doc.get("paragraphs", []):
        alias.update(_alias_map(para["text"]))

    for author in doc.get("authors") or []:
        if not doc.get("paragraphs"):
            continue
        para = doc["paragraphs"][0]
        spans = find_spans(para["text"], author)
        if spans:
            mentions.append(_mention("Researcher", author, author.lower().strip(), doc, para, spans[0][0], spans[0][1]))

    for para in doc.get("paragraphs", []):
        text = para["text"]
        occupied = {}  # span de-duplication is per paragraph, never global

        for surface, (etype, canonical) in TERMS_BY_LENGTH:
            if len(surface) < 2:
                continue
            for a, b in find_spans(text, surface):
                if etype == "Material":
                    span = _material_span(text, a, b)
                    if span is None:
                        continue
                    if span[0] != a:
                        # "Si@N-doped carbon" is a specific specimen, not the carbon class:
                        # record it as a Sample so it cannot be confused with bare "carbon"
                        surface = norm_space(text[span[0]:span[1]]).lower()
                        _add(mentions, occupied, para, "Sample", surface, span[0], span[1], doc)
                        continue
                    a, b = span
                _add(mentions, occupied, para, etype, canonical, a, b, doc)

        for m in FORMULA_TOKEN.finditer(text):
            surface = m.group(0)
            if len(surface) < 3:
                continue
            # "IC50" parses as I + C + 50 but is a metric, not a compound
            if surface.lower() in REGISTRY:
                continue
            parsed = _parse_formula(surface)
            if not parsed:
                continue
            _add(mentions, occupied, para, "Material", parsed, m.start(), m.end(), doc)

        for m in COMPOSITE_RE.finditer(text):
            left, right = m.group(0).split("/", 1)
            if len(left) <= 2 and len(right) <= 2:
                continue  # "ID/IG" is a ratio, not a composite material
            _add(mentions, occupied, para, "Material", m.group(0), m.start(), m.end(), doc)

        for pattern in SAMPLE_PATTERNS:
            for m in pattern.finditer(text):
                surface = norm_space(m.group(0))
                _add(mentions, occupied, para, "Sample", surface.lower(), m.start(), m.end(), doc)

        for short, (etype, canonical) in alias.items():
            for a, b in find_spans(text, short):
                _add(mentions, occupied, para, etype, canonical, a, b, doc)

        if identifiers:
            for token in identifiers:
                if token.lower() in REGISTRY:
                    continue
                for a, b in find_spans(text, token, whole_word=False):
                    _add(mentions, occupied, para, "Material", token.lower(), a, b, doc)

        for sentence_a, sentence_b in split_sentences(text):
            sentence = text[sentence_a:sentence_b]
            if len(sentence) < 60:
                continue
            if not CLAIM_CUES.search(sentence):
                continue
            if not re.search(r"[A-Za-z]", sentence):
                continue
            canonical = norm_space(sentence)[:180]
            claim = _mention("Claim", sentence[:120], canonical, doc, para, sentence_a, sentence_b)
            claim["voice"] = _voice(sentence)
            mentions.append(claim)

    return mentions


def _voice(sentence: str) -> str:
    """Is this the authors' own claim, or a report of someone else's work?

    The rubric asks exactly this ("区分作者自述与他人转述"), so the value is
    stored on every Claim node instead of being left to prose.
    """
    if CITED_CUES.search(sentence):
        return "cited_other"
    if re.search(r"\b(we|our|this work|in this study|herein|here we)\b", sentence, re.I):
        return "authors_own"
    return "unknown"


def _mention(etype, surface, canonical, doc, para, start, end):
    return {
        "type": etype,
        "surface": surface,
        "canonical": canonical,
        "source_id": doc["source_id"],
        "paragraph_id": para["paragraph_id"],
        "section": para.get("section", ""),
        "start": start,
        "end": end,
        "sentence": _sentence_at(para["text"], start),
    }


def _add(mentions, occupied, para, etype, canonical, start, end, doc):
    """Keep the longest non-overlapping mention per type."""
    spans = occupied.setdefault(etype, [])
    for a, b in spans:
        if not (end <= a or start >= b):
            return
    spans.append((start, end))
    mentions.append(_mention(etype, para["text"][start:end], canonical, doc, para, start, end))


def _sentence_at(text, pos):
    for idx, (a, b) in enumerate(split_sentences(text)):
        if a <= pos < b:
            return idx
    return 0
