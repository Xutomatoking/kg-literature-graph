"""Relation extraction: pair-based with type constraints and subject preference.

For each sentence we consider entity pairs whose in-between text contains a
directional cue. Type compatibility decides direction, and a preference order
(Sample before Material before Task) stops a generic noun such as "carbon" from
stealing the subject role from the actual sample.

Precision guards kept from the stricter experiment:
* no cue between the arguments -> no edge;
* same-sentence requirement is absolute;
* a "has_metric" edge needs a reported number in the sentence;
* ``supports`` is emitted once per claim, from the metric/method in that sentence.
"""

from __future__ import annotations

import os
import re

from .extract import attribute_sentence, citation_counts, is_review_document
from .util import norm_space, split_sentences

# 诊断开关：KG_DEBUG_REL=1 时记录每个被丢弃的候选及具体原因（默认关闭，零开销）。
DEBUG_REL = os.environ.get("KG_DEBUG_REL") == "1"
SKIP_LOG = []


def _log_skip(reason, rel, a, b, ctx):
    if not DEBUG_REL:
        return
    SKIP_LOG.append({
        "reason": reason, "rel": rel,
        "subject": a.get("surface"), "subject_type": a.get("type"),
        "object": b.get("surface") if b else None,
        "object_type": b.get("type") if b else None,
        "paragraph": ctx["para"].get("paragraph_id"),
        "source": ctx["doc"].get("source_id"),
        "sentence": ctx["sentence"][:180],
    })

REL_TYPES = {
    # 过程/方法可以作为 uses 的主体（"microwave digestion procedure --uses--> rotor"）；
    # 设备与试剂只作为客体。
    "uses": {"zh": "使用", "subject": ("Sample", "Material", "Task", "Method"),
             "object": ("Method", "Equipment", "Material"), "symmetric": False},
    "has_metric": {"zh": "指标取值", "subject": ("Sample", "Material", "Task", "Method"),
                   "object": ("Metric",), "symmetric": False},
    "outperforms": {"zh": "优于", "subject": ("Sample", "Material", "Method"),
                    "object": ("Sample", "Material", "Method"), "symmetric": False},
    "compares_with": {"zh": "比较", "subject": ("Sample", "Material", "Method", "Metric"),
                      "object": ("Sample", "Material", "Method", "Metric"), "symmetric": True},
    "supports": {"zh": "支持", "subject": ("Metric", "Method", "Task"), "object": ("Claim",), "symmetric": False},
    "contradicts": {"zh": "矛盾", "subject": ("Claim",), "object": ("Claim",), "symmetric": True},
    "instance_of": {"zh": "实例属于", "subject": ("Sample",), "object": ("Material",), "symmetric": False},
    # domain packs (biomedical); same evidence rules, different cue vocabulary
    # associated_with also covers instrument-to-instrument association (EDS
    # attached to SEM); a dedicated attached_to would be more precise and is
    # recorded as a known gap rather than silently renamed.
    "associated_with": {"zh": "相关", "subject": ("Sample", "Material", "Metric", "Task", "Method", "Equipment"),
                        "object": ("Sample", "Material", "Metric", "Task", "Method", "Equipment"), "symmetric": True},
    "regulates": {"zh": "调控", "subject": ("Sample", "Material", "Method", "Metric"),
                  "object": ("Sample", "Material", "Metric"), "symmetric": False},
    "interacts_with": {"zh": "相互作用", "subject": ("Sample", "Material"),
                       "object": ("Sample", "Material"), "symmetric": True},
}

CUES = [
    (re.compile(r"\b(?:outperform\w*|better than|higher than|greater than|superior(?: to)?|"
                r"exceed\w*|surpass\w*|\bbest\b)\b", re.I),
     "outperforms", 0.9),
    # "a higher carbon loading than LFP-20": comparative separated from "than"
    (re.compile(r"\b(?:higher|greater|better|superior|lower|less|worse)\b[^.;]{0,40}?\bthan\b", re.I),
     "outperforms", 0.85),
    (re.compile(r"\b(?:lower than|less than|worse than|inferior to)\b", re.I), "outperforms", 0.7),
    (re.compile(r"\b(?:compared? (?:with|to)|versus|vs\.?|relative to|in comparison (?:with|to))\b", re.I),
     "compares_with", 0.85),
    (re.compile(r"\b(?:using|used (?:for|as|to)|via|employ\w*|adopt\w*|prepared (?:by|via)|characteri[sz]ed by|analy[sz]ed by|measured by|based on|through)\b", re.I),
     "uses", 0.8),
    (re.compile(r"\b(?:exhibited|showed|delivered|achieved|reached|retained|maintained|measured|determined|obtained|yielded)\b", re.I),
     "has_metric", 0.75),
    # 过程/设备："digestion was performed with an ETHOS EASY system"
    (re.compile(r"\b(?:performed with|equipped with|operated with|carried out with)\b", re.I),
     "uses", 0.8),
    # 调控/影响："increasing S/L ratio ... decline in extraction ... dominant effect"
    (re.compile(r"\b(?:regulat\w*|modulat\w*|govern\w*|dominant|mitigat\w*|hinder\w*|"
                r"promot\w*|suppress\w*|enhanc\w*|increas\w*|decreas\w*|declin\w*|reduc\w*)\b", re.I),
     "regulates", 0.7),
]

SUPPORT_CUE = re.compile(
    r"\b(?:indicat\w*|suggest\w*|confirm\w*|demonstrat\w*|reveal\w*|consistent with|attribut\w*)\b", re.I)
NEGATIVE = re.compile(r"\b(?:lower than|less than|worse than|inferior to|decreas\w*|reduc\w*|suppress\w*)\b", re.I)
POSITIVE = re.compile(r"\b(?:higher|increas\w*|enhanc\w*|improv\w*|promising|superior|boost\w*|facilitat\w*)\b", re.I)
CONTRAST_CUE = re.compile(r"\b(?:in contrast|contrary to|whereas|unlike|however|conflict\w*|inconsistent with|contradict\w*)\b", re.I)
NUMBER = re.compile(r"\d+(?:\.\d+)?\s*(?:%|mAh|mA|S\s*cm|S/cm|nm|mV|V\b|\u00b0C|\u2103|h\b|cycles?|F\s*g|W\s*kg|MPa|ppm|mol)", re.I)
# a value that actually measures something, e.g. "725 mAh g-1", "94 %", "0.8 S cm-1"
UNIT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|mAh\s*g(?:\^?-?1)?|mAh/g|mAh|mA\s*h|mA\s*g(?:\^?-?1)?|mA/g|"
    r"S\s*cm(?:\^?-?1)?|S/cm|nm|\u00b5m|\u03bcm|mV|\u00b0C|\u2103|MPa|ppm|mol|W\s*kg(?:\^?-?1)?|F\s*g(?:\^?-?1)?)",
    re.I)
CONDITION = re.compile(
    r"(?:\bat\b|\bunder\b|\bfrom\b|\bbetween\b)\s+"
    r"(?:-?\d+(?:\.\d+)?\s*(?:\u00b0C|\u2103|C\b|K\b|V\b|MPa|bar|mA|A\s*g|mAh|h\b|cycles?|%))",
    re.I)

MAX_GAP = 170
PREFERENCE = {"Sample": 0, "Material": 1, "Task": 2, "Method": 3, "Metric": 4}

# 从句边界：触发词只能连接同一从句内的主客体。分号、以及
# "and/but + 主语/助动词"、", which/whereas/while/but" 都算换从句。
# 列表中的 "and H2O2" 前面是名词、不是主语，因此不算换句。
CLAUSE_BREAK = re.compile(
    r"(?:;|\b(?:and|but)\s+(?:the|this|that|these|those|it|its|they|their|we|our|"
    r"was|were|is|are|has|have|can|may)\b|,\s*(?:which|whereas|while|but)\b)", re.I)

# regulates 的客体必须是**被影响的结果**（提取率、回收率、容量、性能、反应过程…），
# 不能是酸浓度、S/L 比这类影响因素，也不能是普通材料。
FACTOR_LIKE = re.compile(r"(concentration|ratio|temperature|\btime\b|\bph\b|loading|"
                         r"content|amount|flow rate|stirring)", re.I)
RESULT_OBJECTS = ("extraction", "recovery", "capacity", "efficiency", "selectivity",
                  "performance", "stability", "yield", "purity", "dissolution",
                  "crystallization", "precipitation", "leaching", "reaction", "kinetics")

# 只有这些才配得上"过程使用的试剂"；carbon / phosphate 这类普通材料不算。
REAGENT_OBJECT = re.compile(
    r"(acid|hcl|hno3|h2o2|peroxide|solvent|ethanol|isopropanol|methanol|naoh|koh|"
    r"sulfuric|nitric|hydrochloric|oxalic|succinic|citric|ammonia|edta)", re.I)

# 被动表征句式："X was analyzed/characterized/measured by <仪器>"。
# 这种句子里 X 是被表征对象；只有表征类方法本身才能"使用"仪器。
CHARACTERIZATION_CUE = re.compile(
    r"\b(?:analy[sz]ed|characteri[sz]ed|measured|examined|investigated|recorded|collected|"
    r"performed|carried out)\s+by\b", re.I)
PREP_CUE = re.compile(r"^(with|using|via|in|containing|from|by)", re.I)
CHARACTERIZATION_SUBJECT = re.compile(
    r"(x-?ray|xrd|sem|tem|stem|icp|spectro|diffract|chromat|microscop|"
    r"analysis|characteri[sz]ation|measurement)", re.I)

# "replacing A with B" / "substituting A with B" / "instead of A"：
# A 与 B 是替代方案，不是调控因素；这类句子里的方向通常是条件式（could/may）。
REPLACEMENT = re.compile(r"\b(?:replac\w+|substitut\w+|instead of)\b", re.I)

# 测量目的句："EIS measurements were conducted to determine …" 没有给任何样品绑定数值
PURPOSE = re.compile(r"(?:conducted|performed|carried out)\s+to\s+"
                     r"(?:determine|investigate|identify|evaluate|examine|assess)", re.I)

# 测试电池构型（SS|GPE|Li、LFP|ZF-GPE-V5|Li）是表征/测试装置，不是比较对象或调控因素。
CELL_CONFIG = re.compile(r"[|\uff5c]")

# 统计量：值常常没有单位（"RMSE = 3.27"、"R2 = 0.95"），按指标名 + 数字即可绑定。
STAT_METRICS = {"RMSE", "R\u00b2", "adjusted R\u00b2", "MAE", "RSD", "z-score",
                "recovery", "uncertainty", "expanded uncertainty", "F1 score", "AUC"}

# metrics where "higher than" is a performance claim rather than a property comparison
PERFORMANCE = {
    "capacity", "discharge capacity", "charge capacity", "specific capacity",
    "rate capability", "capacity retention", "cycling stability",
    "coulombic efficiency", "initial coulombic efficiency",
    "ionic conductivity", "electronic conductivity", "energy density", "power density",
    "energy efficiency", "capacity fade",
}

# outcomes of a production step; they belong to the process, not to a material
PROCESS_METRICS = {"yield", "conversion", "selectivity", "purity"}

# 方向已知的指标：只有这些才允许把 "higher/lower than" 翻成 outperforms。
# 未知方向的指标只陈述差异（compares_with），不猜优劣。
DIRECTION = {
    "rmse": "lower", "mae": "lower", "rsd": "lower", "error": "lower",
    "r\u00b2": "higher", "adjusted r\u00b2": "higher",
    "recovery": "higher", "capacity": "higher", "specific capacity": "higher",
    "capacity retention": "higher", "coulombic efficiency": "higher",
    "efficiency": "higher", "selectivity": "higher", "purity": "higher",
    "yield": "higher",
}
EXPLICIT_BETTER = re.compile(
    r"\b(?:superior|best|better|outperform\w*|surpass\w*|exceed\w*)\b", re.I)
EXTENDED_PERFORMANCE = PERFORMANCE | set(DIRECTION)

# "capacity increases with carbon content" is a trend, not a measured value
TREND = re.compile(r"\b(?:increase[sd]?|decrease[sd]?|grow[s]?|grew|drop[s]?|dropped|"
                   r"scale[sd]?|vary|varies|varying)\s+(?:with|along|as)\b", re.I)

# capacity-like metrics must not be attached to a current-density value
CAPACITY_METRICS = {"capacity", "discharge capacity", "charge capacity",
                    "specific capacity", "capacity retention"}


# Instruments are characterized-object tools, not things a sample "uses" in passive
# voice ("X was analysed by SEM"). See role_guard in _pairs.
INSTRUMENTS = re.compile(
    r"(scanning electron microscop|transmission electron microscop|x-ray diffract|"
    r"x-ray photoelectron|atomic force microscop|raman|nuclear magnetic resonance|"
    r"electrochemical impedance|cyclic voltammetr|\bsem\b|\btem\b|\bstem\b|\bxrd\b|"
    r"\bxps\b|\bafm\b|\bftir\b|\beis\b|\bcv\b|\bbet\b|\btga\b|\bdsc\b|rietveld|diffractometer|spectrometer)", re.I)

# Ingredients named in a process sentence perform nothing: "synthesized with
# carbon precursors, employing spray drying" is not "carbon uses spray drying".
REAGENT = re.compile(
    r"\b(carbon|citric acid|sugar|isopropanol|ethanol|solvent|binder|precursor|"
    r"carbon source|carbon precursor|additive|reagent|surfactant|chelating agent)\b", re.I)


def extract_relations(doc: dict, mentions: list, extra_cues=None) -> list:
    cue_list = list(CUES) + list(extra_cues or [])
    edges = []
    by_para = {}
    for men in mentions:
        by_para.setdefault(men["paragraph_id"], []).append(men)

    for para in doc.get("paragraphs", []):
        # metadata_paragraph_guard: the synthesised author/DOI paragraph
        # supports authored_by only. A "uses" edge from a title line is
        # an attribution error, not a relation in the paper.
        if para.get("paragraph_id") == "__metadata__":
            continue
        local_all = sorted(by_para.get(para["paragraph_id"], []), key=lambda m: (m["start"], m["end"]))
        if len(local_all) < 2:
            continue
        text = para["text"]
        previous = None
        own_seen = False
        cited_seen = False
        review = is_review_document(doc)
        spans = list(split_sentences(text))
        counts = citation_counts(para, spans)
        for s_idx, (s_start, s_end) in enumerate(spans):
            sentence = text[s_start:s_end]
            # attribution is computed for every sentence, including those with a
            # single mention: the next sentence may inherit from it.
            cites = counts[s_idx] if s_idx < len(counts) else 0
            att, basis, inherited = attribute_sentence(
                sentence, previous, para.get("section", ""), own_seen, review,
                cites, cited_seen, para.get("kind") in ("figure", "table"))
            if cites:
                cited_seen = True
            if att == "authors_own" and basis == "explicit_own":
                own_seen = True
            previous = {"attribution": att,
                        "evidence": {"source_id": doc["source_id"],
                                     "paragraph_id": para["paragraph_id"],
                                     "quote": sentence}}
            local = [m for m in local_all if s_start <= m["start"] and m["end"] <= s_end]
            if len(local) < 2:
                continue
            ctx = {
                "doc": doc, "para": para, "s_start": s_start, "s_end": s_end,
                "s_idx": s_idx, "sentence": sentence,
                "attribution": att,
                "attribution_basis": basis,
                "attribution_source": inherited,
                "condition": _condition(sentence),
                "has_number": bool(NUMBER.search(sentence)),
            }
            edges.extend(_pairs(local, ctx, cue_list))
            edges.extend(_supports(local, ctx))
    return _prefer_subjects(_dedupe(edges))


def _pairs(local, ctx, cue_list):
    out = []
    sentence = ctx["sentence"]
    for i in range(len(local)):
        for j in range(i + 1, len(local)):
            a, b = local[i], local[j]
            gap = _gap(sentence, a, b, ctx["s_start"])
            if len(gap) > MAX_GAP:
                continue
            if CLAUSE_BREAK.search(gap):
                _log_skip("cross_clause", "?", a, b, ctx)
                continue
            cue = _best_cue(gap, cue_list)
            if cue is None:
                # Only accept it when the sentence actually carries a value for the
                # metric (a unit-bearing number or a statistical quantity such as
                # "RMSE = 3.27"); otherwise it is plain co-occurrence.
                subject_types = ("Sample", "Material", "Task", "Method")
                numbers = (a["type"] == "Metric" and b["type"] in subject_types) or \
                          (b["type"] == "Metric" and a["type"] in subject_types)
                if numbers and len(gap) <= 120:
                    metric, subject = (a, b) if a["type"] == "Metric" else (b, a)
                    # 测量目的句不产生指标边
                    if PURPOSE.search(ctx["sentence"]):
                        continue
                    # a trend sentence ("capacity increases with carbon content")
                    # reports a direction, not a value for this subject
                    if TREND.search(ctx["sentence"]):
                        continue
                    rel_metric = metric["start"] - ctx["s_start"]
                    # 数值必须紧跟在指标之后（"ionic conductivity of 4.88"），
                    # 句子里别处的温度/时间数字不算这个指标的值。
                    window = ctx["sentence"][rel_metric: rel_metric + 70]
                    stat_metric = metric["canonical"] in STAT_METRICS
                    unit_match = UNIT.search(window)
                    has_value = bool(unit_match) or (stat_metric and bool(NUMBER.search(window)))
                    # 只有 °C 时，除非指标本身是温度，否则不绑定
                    if (unit_match and "\u00b0C" in unit_match.group(0)
                            and "temperature" not in metric["canonical"].lower()):
                        has_value = False
                    # "10% citric acid" is a number, not a measurement of the metric;
                    # require a value that carries a unit next to the metric.
                    if has_value and not (
                            metric["canonical"] in PROCESS_METRICS and subject["type"] not in ("Task", "Method")):
                        out.append(_edge("has_metric", subject, metric, ctx, gap, 0.55))
                continue
            rel, weight, cue_start, cue_text = cue
            if rel == "has_metric":
                if not ctx["has_number"]:
                    continue
                # a process yield belongs to the process, never to a reagent:
                # "FePO4 produced with high yield" is not "FePO4 measures yield"
                metric_here = a if a["type"] == "Metric" else (b if b["type"] == "Metric" else None)
                if metric_here and metric_here["canonical"] in PROCESS_METRICS:
                    other = b if metric_here is a else a
                    if other["type"] not in ("Task", "Method"):
                        continue
                if metric_here and metric_here["canonical"] in CAPACITY_METRICS:
                    # "1C corresponds to 170 mA g-1" is a current density, not a capacity
                    offset = metric_here["start"] - ctx["s_start"]
                    window = ctx["sentence"][max(0, offset - 20): offset + 90]
                    if re.search(r"\bmA\s*g", window, re.I) and not re.search(r"mAh", window, re.I):
                        continue
            if rel == "outperforms":
                # 只有两种情况允许"优于"：明确的优劣词，或方向已知的指标。
                # 未知方向的指标把比较降级为 compares_with，不猜方向。
                explicit = bool(EXPLICIT_BETTER.search(gap))
                directional = any(m["type"] == "Metric" and (m["canonical"] or "").lower() in DIRECTION for m in local)
                if not explicit and not directional:
                    rel = "compares_with"
                    weight = 0.6
                if not _comparable(a, b):
                    _log_skip("outperforms_not_comparable", rel, a, b, ctx)
                    continue
            if rel == "compares_with":
                # specimens with specimens, models with models, materials with materials:
                # a class-level material against one specimen is discourse, not a comparison.
                if not _comparable(a, b):
                    _log_skip("compares_with_not_comparable", rel, a, b, ctx)
                    continue
            resolved = _resolve(rel, a, b)
            if not resolved:
                _log_skip("type_incompatible", rel, a, b, ctx)
            for subj, obj in resolved:
                if rel in ("compares_with", "outperforms", "regulates") and (
                        CELL_CONFIG.search(str(subj.get("canonical") or ""))
                        or CELL_CONFIG.search(str(obj.get("canonical") or ""))):
                    _log_skip("cell_config_not_comparable", rel, subj, obj, ctx)
                    continue
                if rel == "regulates" and not _regulates_subject_ok(subj):
                    _log_skip("regulates_subject_not_factor", rel, subj, obj, ctx)
                    continue
                # regulates 只能指向被影响的结果，不能把影响因素或普通材料当客体
                if rel == "regulates" and not _regulates_object_ok(obj, subj):
                    _log_skip("regulates_object_not_result", rel, subj, obj, ctx)
                    continue
                # "Replacing graphite with lithium metal could increase energy density"：
                # 替换对象不是调控因素，且 modal "could" 表示方向未定，不建 regulates。
                if (rel == "regulates" and obj.get("type") == "Metric"
                        and REPLACEMENT.search(ctx["sentence"])):
                    _log_skip("replacement_not_regulation", rel, subj, obj, ctx)
                    continue
                # uses 的主体必须是**过程/方法**；材料、样品、试剂、设备都不"使用"东西。
                if rel == "uses":
                    if subj.get("type") != "Method":
                        _log_skip("uses_subject_not_process", rel, subj, obj, ctx)
                        continue
                    if obj.get("type") not in ("Method", "Equipment", "Material"):
                        _log_skip("uses_object_role", rel, subj, obj, ctx)
                        continue
                    # Material 客体：必须是介词宾语（紧跟 with/using/via 之后）。
                    # 碳源、还原剂、沉淀剂、催化剂、耗材都合法；但不接受句中更远处
                    # 被别的动词支配的材料/产物。
                    if obj.get("type") == "Material":
                        if not PREP_CUE.match((cue_text or "").strip()):
                            _log_skip("material_object_needs_preposition", rel, subj, obj, ctx)
                            continue
                        after = obj["start"] - (ctx["s_start"] + cue_start + len(cue_text))
                        if not (0 <= after <= 60):
                            _log_skip("uses_object_not_governed_by_cue", rel, subj, obj, ctx)
                            continue
                    # 设备客体：方法使用仪器合法（XRD characterization → diffractometer）；
                    # 但"X was analyzed by diffractometer"里的 X 是被表征对象，
                    # 只有表征类方法本身才能作为仪器使用的主体。
                    if (obj.get("type") == "Equipment"
                            and CHARACTERIZATION_CUE.search(gap)
                            and not CHARACTERIZATION_SUBJECT.search(
                                str(subj.get("canonical") or ""))):
                        _log_skip("passive_characterization_instrument", rel, subj, obj, ctx)
                        continue
                # role_guard: a method cannot use another method (model application is
                # reported as supports/compares_with, not as `uses`).
                if rel == "uses" and obj.get("type") == "Method":
                    _log_skip("method_uses_method", rel, subj, obj, ctx)
                    continue
                # circular_support_guard: reject only when the conclusion adds
                # nothing beyond restating the technique ("... consistent with the
                # AFM observations", "Raman spectroscopy supports these findings").
                # A method name inside an independent conclusion is fine.
                if rel == "supports" and obj["type"] == "Claim":
                    claim_text = (obj.get("canonical") or "").lower()
                    # 指标自述自己不是证据："greater surface area ... indicating ...
                    # surface area increased"。这与"方法名出现在结论里"是两回事，
                    # 指标规则保留，方法名规则只拒真正复述。
                    if (subj.get("type") == "Metric"
                            and (subj.get("surface") or "").lower() in claim_text):
                        _log_skip("metric_self_support", rel, subj, obj, ctx)
                        continue
                    if _circular_support(obj.get("canonical") or "",
                                         str(subj.get("canonical") or ""),
                                         str(subj.get("surface") or "")):
                        _log_skip("circular_support", rel, subj, obj, ctx)
                        continue
                if rel == "outperforms" and not EXPLICIT_BETTER.search(gap):
                    # Direction comes from the metric, not from the word "higher":
                    # "higher RMSE" is worse, "higher capacity" is better.
                    metric = next((m for m in local if m["type"] == "Metric"
                                   and (m["canonical"] or "").lower() in DIRECTION), None)
                    if metric:
                        better = DIRECTION[(metric["canonical"] or "").lower()]
                        says_higher = bool(re.search(r"\b(?:higher|greater|increas\w*)\b", gap, re.I))
                        worse = ((better == "lower" and says_higher)
                                 or (better == "higher" and not says_higher))
                        if worse:
                            subj, obj = obj, subj
                out.append(_edge(rel, subj, obj, ctx, gap, weight))
    return out


def _comparable(a, b):
    """Same kind on both sides: specimen/specimen, material/material, model/model."""
    return a["type"] == b["type"] and a["type"] in ("Sample", "Material", "Method")


def _regulates_subject_ok(subj):
    """The controlling factor of an influence predicate, not any nearby noun.

    "temperature", "VIPS content", "addition of VIPS", "increasing cross-link
    density" are factors; a coordinate result ("segmental motion") or a plain
    material ("polymer") is not.
    """
    name = (subj.get("canonical") or "").lower()
    if subj.get("type") == "Method":
        return True
    return bool(re.search(r"(content|concentration|temperature|ratio|ph\b|addition|"
                          r"incorporation|doping|coating|loading|density|composition)", name))


def _regulates_object_ok(obj, subj):
    """Regulated object must be an affected result; factor-vs-factor is the C1 error.

    A *process* may regulate pH/temperature (so factors are allowed as objects when
    the subject is a process), but two factors cannot regulate each other.
    """
    name = (obj.get("canonical") or "").lower()
    if obj["type"] == "Metric":
        if FACTOR_LIKE.search(name) and subj.get("type") == "Metric":
            return False
        return True
    return obj["type"] == "Method" or any(key in name for key in RESULT_OBJECTS)


def _best_cue(gap, cue_list):
    best = None
    for pattern, rel, weight in cue_list:
        match = pattern.search(gap)
        if not match:
            continue
        score = (weight, -match.start())
        if best is None or score > best[0]:
            best = (score, rel, weight, match.start(), match.group(0))
    return (best[1], best[2], best[3], best[4]) if best else None


def _resolve(rel, a, b):
    spec = REL_TYPES[rel]
    subject_types, object_types = spec["subject"], spec["object"]

    def ok(subj, obj):
        return subj["type"] in subject_types and obj["type"] in object_types

    if ok(a, b) and a["canonical"] != b["canonical"]:
        return [(a, b)]
    if ok(b, a) and a["canonical"] != b["canonical"]:
        return [(b, a)]
    if rel == "has_metric":
        # "the discharge capacity of LFP reached 150 mAh/g"
        if a["type"] == "Metric" and b["type"] in subject_types:
            return [(b, a)]
        if b["type"] == "Metric" and a["type"] in subject_types:
            return [(a, b)]
    return []


def _supports(local, ctx):
    out = []
    claims = [m for m in local if m["type"] == "Claim"]
    if not claims:
        return out
    # "This work demonstrates ..." is the claim itself; nothing in that sentence
    # is evidence for the claim, so no support edge may be drawn from it
    if re.match(r"\s*(?:this|the present)\s+(?:work|study|paper|review)\b", ctx["sentence"], re.I):
        return out
    cue = SUPPORT_CUE.search(ctx["sentence"])
    if not cue:
        return out
    cue_abs = ctx["s_start"] + cue.start()
    cue_text = cue.group(0).lower()
    claim = claims[0]
    candidates = [m for m in local if m["type"] in ("Metric", "Method") and m is not claim]
    # "consistent with the Raman analyses": evidence follows the cue.
    # "XRD ..., suggesting that ...": evidence precedes a participial cue.
    if cue_text.endswith("ing"):
        candidates = [m for m in candidates if m["start"] <= cue_abs]
    else:
        candidates = [m for m in candidates if m["start"] >= cue_abs]
    if ctx["has_number"]:
        candidates.sort(key=lambda m: (m["type"] != "Metric", abs(m["start"] - claim["start"])))
    elif not candidates:
        return out
    if candidates:
        chosen = candidates[0]
        claim_low = (claim.get("canonical") or "").lower()
        # 指标自述：证据就是结论里重复的那个指标，属循环（与"方法名"规则分开）。
        if chosen["type"] == "Metric" and (chosen.get("surface") or "").lower() in claim_low:
            return out
        # circular_support_guard: see _circular_support. Only a conclusion that
        # merely restates the technique is rejected; "XRD reveals an olivine
        # structure" is legitimate support even though it names XRD.
        if _circular_support(claim.get("canonical") or "",
                             str(chosen.get("canonical") or ""),
                             str(chosen.get("surface") or "")):
            return out
        out.append(_edge("supports", chosen, claim, ctx,
                         _gap(ctx["sentence"], chosen, claim, ctx["s_start"]), 0.7))
    return out


SUPPORT_STOPWORDS = {
    "the", "and", "with", "were", "was", "are", "is", "that", "this", "these",
    "findings", "finding", "observations", "observation", "results", "result",
    "data", "supports", "support", "supported", "consistent", "using", "used",
    "for", "from", "their", "also", "such", "which", "have", "has", "been",
}


def _circular_support(claim_text, canonical, surface):
    """True only when the conclusion restates the technique instead of concluding.

    Legit:  "XRD reveals an olivine structure without detectable impurity phases."
    Circular: "... consistent with the AFM observations" / "Raman spectroscopy
    supports these findings" -- the claim carries no independent proposition.
    """
    text = (claim_text or "").lower()
    names = [n.lower() for n in (canonical, surface) if n]
    if not any(n in text for n in names):
        return False
    joined = "|".join(re.escape(n) for n in names)
    if re.search(r"consistent with\s+(the\s+)?(%s\s+)?(observations?|analyses|results|"
                 r"findings|data)" % joined, text):
        return True
    stripped = text
    for name in names:
        stripped = stripped.replace(name, " ")
    words = [w for w in re.findall(r"[a-z]{3,}", stripped) if w not in SUPPORT_STOPWORDS]
    return len(words) <= 3


def _acronym(label):
    """'atomic force microscopy' -> 'afm'; single-word labels have no acronym."""
    words = re.findall(r"[A-Za-z]+", label or "")
    if len(words) < 2:
        return ""
    return "".join(w[0] for w in words).lower()


PRODUCTION_VERB = re.compile(
    r"\b(?:was|were|is|are|has been|have been)?\s*"
    r"(prepared|synthesi[sz]ed|fabricated|produced|obtained|made|formed|deposited|grown|"
    r"applied|coated|annealed|calcined|treated|processed|manufactured|assembled|"
    r"sintered|ground|milled|dried|washed|mixed|dissolved|precipitated|spray-dried|"
    r"lithiated|carboni[sz]ed|preparation|synthesis|fabrication|production|deposition|"
    r"formation|calcination|purification)\b", re.I)


def _product_of_process(sentence, subject, obj, s_start):
    """True when the subject is what the process produced, not who performed it.

    Covers "X was prepared using M", "X is produced through M" and
    "X ... an ex situ coating is applied ... through M": the method sits after a
    production verb that takes X as its object.
    """
    a_end = subject["end"] - s_start
    b_start = obj["start"] - s_start
    if not (0 <= a_end < b_start <= len(sentence)):
        return False
    return bool(PRODUCTION_VERB.search(sentence[a_end:b_start]))


NOUN_PREP = re.compile(
    r"(preparation|synthesis|fabrication|production|deposition|formation|growth)\s+of\s+"
    r"(?:[\w\u2010-\u2015-]+\s+){0,3}$", re.I)


def _noun_phrase_product(sentence, subject, s_start):
    """'the preparation of iron phosphate via co-precipitation' -- product, not agent."""
    a = subject["start"] - s_start
    if a < 0:
        return False
    return bool(NOUN_PREP.search(sentence[max(0, a - 40):a]))


def _edge(rel, subj, obj, ctx, gap, weight):
    # a fallback edge (no connective, number only) is never "direct"
    strength = "direct" if len(gap) <= 90 and weight > 0.6 else "supported"
    return {
        "type": rel,
        "subject": subj,
        "object": obj,
        "source_id": ctx["doc"]["source_id"],
        "paragraph_id": ctx["para"]["paragraph_id"],
        "section": ctx["para"].get("section", ""),
        "sentence_index": ctx["s_idx"],
        "start": ctx["s_start"],
        "end": ctx["s_end"],
        "evidence_strength": strength,
        "attribution": ctx["attribution"],
        "attribution_basis": ctx["attribution_basis"],
        "attribution_source": ctx["attribution_source"],
        "condition": ctx["condition"],
        "polarity": "negative" if NEGATIVE.search(gap) else "positive",
        "cue": gap[:60],
        "confidence": round(weight * (1.0 if strength == "direct" else 0.8), 2),
    }


def _gap(sentence, a, b, s_start):
    a0, a1 = a["start"] - s_start, a["end"] - s_start
    b0, b1 = b["start"] - s_start, b["end"] - s_start
    if a1 <= b0:
        return sentence[a1:b0]
    if b1 <= a0:
        return sentence[b1:a0]
    return ""


def _condition(sentence):
    match = CONDITION.search(sentence)
    return norm_space(match.group(0)) if match else None


def _dedupe(edges):
    seen = {}
    for edge in edges:
        key = (edge["type"], edge["subject"]["canonical"], edge["object"]["canonical"],
               edge["paragraph_id"])
        prev = seen.get(key)
        if prev is None or edge["confidence"] > prev["confidence"]:
            seen[key] = edge
    return list(seen.values())


def _prefer_subjects(edges):
    """One subject per (relation, object, paragraph, subject type).

    The subject type is part of the key so that two specimens characterised by
    the same method both stay in the graph; only a generic Material loses to a
    Sample for the same object.
    """
    best = {}
    for edge in edges:
        key = (edge["type"], edge["object"]["canonical"], edge["paragraph_id"],
               edge["subject"]["type"])
        rank = (PREFERENCE.get(edge["subject"]["type"], 9), -edge["confidence"])
        if key not in best or rank < best[key][0]:
            best[key] = (rank, edge)
    keep = {id(edge) for _rank, edge in best.values()}
    return [e for e in edges if id(e) in keep]


def polarity(text: str) -> int:
    pos = len(POSITIVE.findall(text))
    neg = len(NEGATIVE.findall(text))
    if pos > neg:
        return 1
    if neg > pos:
        return -1
    return 0


def find_cross_paper_conflicts(graph, claim_nodes):
    """Cross-paper contradictions: same metric, opposite direction, contrast cue."""
    out = []
    by_id = {n["id"]: n for n in graph["nodes"]}
    metrics = {n["id"]: n for n in graph["nodes"] if n["type"] == "Metric"}
    claims_by_metric = {}
    for edge in graph["edges"]:
        if edge["type"] != "supports":
            continue
        subj = by_id.get(edge["subject_id"])
        obj = by_id.get(edge["object_id"])
        if not subj or not obj or obj["type"] != "Claim" or subj["type"] != "Metric":
            continue
        claims_by_metric.setdefault(subj["id"], {}).setdefault(edge["source_id"], []).append(obj)

    for metric_id, per_source in claims_by_metric.items():
        if len(per_source) < 2:
            continue
        sources = sorted(per_source)[:2]
        for a in per_source[sources[0]]:
            for b in per_source[sources[1]]:
                pa, pb = polarity(a["canonical"]), polarity(b["canonical"])
                if pa == 0 or pb == 0 or pa == pb:
                    continue
                contrast = CONTRAST_CUE.search(a["canonical"]) or CONTRAST_CUE.search(b["canonical"])
                if not contrast:
                    continue
                out.append({
                    "type": "contradicts",
                    "subject": a,
                    "object": b,
                    "metric": metrics[metric_id]["canonical"],
                    "derivation": "cross_paper_polarity_conflict",
                    "evidence_strength": "supported",
                    "attribution": "authors_own",
                    "confidence": 0.6,
                    "contrast_cue": contrast.group(0),
                })
    return out




