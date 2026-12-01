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

import re

from .extract import CITED_CUES
from .util import norm_space, split_sentences

REL_TYPES = {
    "uses": {"zh": "使用", "subject": ("Sample", "Material", "Task"), "object": ("Method",), "symmetric": False},
    "has_metric": {"zh": "指标取值", "subject": ("Sample", "Material", "Task"), "object": ("Metric",), "symmetric": False},
    "outperforms": {"zh": "优于", "subject": ("Sample", "Material"), "object": ("Sample", "Material"), "symmetric": False},
    "compares_with": {"zh": "比较", "subject": ("Sample", "Material"), "object": ("Sample", "Material"), "symmetric": True},
    "supports": {"zh": "支持", "subject": ("Metric", "Method"), "object": ("Claim",), "symmetric": False},
    "contradicts": {"zh": "矛盾", "subject": ("Claim",), "object": ("Claim",), "symmetric": True},
    "instance_of": {"zh": "实例属于", "subject": ("Sample",), "object": ("Material",), "symmetric": False},
    # domain packs (biomedical); same evidence rules, different cue vocabulary
    "associated_with": {"zh": "相关", "subject": ("Sample", "Material", "Metric", "Task"),
                        "object": ("Sample", "Material", "Metric", "Task"), "symmetric": True},
    "regulates": {"zh": "调控", "subject": ("Sample", "Material", "Method"),
                  "object": ("Sample", "Material", "Metric"), "symmetric": False},
    "interacts_with": {"zh": "相互作用", "subject": ("Sample", "Material"),
                       "object": ("Sample", "Material"), "symmetric": True},
}

CUES = [
    (re.compile(r"\b(?:outperform\w*|better than|higher than|greater than|superior to|exceed\w*|surpass\w*)\b", re.I),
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

# "capacity increases with carbon content" is a trend, not a measured value
TREND = re.compile(r"\b(?:increase[sd]?|decrease[sd]?|grow[s]?|grew|drop[s]?|dropped|"
                   r"scale[sd]?|vary|varies|varying)\s+(?:with|along|as)\b", re.I)

# capacity-like metrics must not be attached to a current-density value
CAPACITY_METRICS = {"capacity", "discharge capacity", "charge capacity",
                    "specific capacity", "capacity retention"}


def extract_relations(doc: dict, mentions: list, extra_cues=None) -> list:
    cue_list = list(CUES) + list(extra_cues or [])
    edges = []
    by_para = {}
    for men in mentions:
        by_para.setdefault(men["paragraph_id"], []).append(men)

    for para in doc.get("paragraphs", []):
        local_all = sorted(by_para.get(para["paragraph_id"], []), key=lambda m: (m["start"], m["end"]))
        if len(local_all) < 2:
            continue
        text = para["text"]
        for s_idx, (s_start, s_end) in enumerate(split_sentences(text)):
            local = [m for m in local_all if s_start <= m["start"] and m["end"] <= s_end]
            if len(local) < 2:
                continue
            sentence = text[s_start:s_end]
            ctx = {
                "doc": doc, "para": para, "s_start": s_start, "s_end": s_end,
                "s_idx": s_idx, "sentence": sentence,
                "cited": bool(CITED_CUES.search(sentence)),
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
            cue = _best_cue(gap, cue_list)
            if cue is None:
                # Only accept it when a number+unit is present and the two arguments
                # are adjacent, otherwise it is plain co-occurrence.
                numbers = (a["type"] == "Metric" and b["type"] in ("Sample", "Material", "Task")) or \
                          (b["type"] == "Metric" and a["type"] in ("Sample", "Material", "Task"))
                if numbers and len(gap) <= 60:
                    metric, subject = (a, b) if a["type"] == "Metric" else (b, a)
                    # a trend sentence ("capacity increases with carbon content")
                    # reports a direction, not a value for this subject
                    if TREND.search(ctx["sentence"]):
                        continue
                    rel_metric = metric["start"] - ctx["s_start"]
                    # the value normally follows the metric ("capacity of 725 mAh g-1");
                    # a percentage that precedes it is usually a recipe, not a result
                    window = ctx["sentence"][rel_metric: rel_metric + 120]
                    # "10% citric acid" is a number, not a measurement of the metric;
                    # require a value that carries a unit next to the metric.
                    if UNIT.search(window) and not (
                            metric["canonical"] in PROCESS_METRICS and subject["type"] not in ("Task", "Method")):
                        out.append(_edge("has_metric", subject, metric, ctx, gap, 0.55))
                continue
            rel, weight = cue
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
                # "a higher carbon loading than LFP-20" compares a property, not performance;
                # an outperforms claim needs a performance metric and two specimens.
                performs = any(
                    m["type"] == "Metric" and m["canonical"] in PERFORMANCE for m in local)
                if not performs or a["type"] != "Sample" or b["type"] != "Sample":
                    continue
            if rel == "compares_with":
                # specimen against specimen: "LFP-30 compared with LFP-20".
                # A class-level material on either side is usually discourse or a
                # different referent, so it is not enough to have one sample.
                if a["type"] != "Sample" or b["type"] != "Sample":
                    continue
            for subj, obj in _resolve(rel, a, b):
                out.append(_edge(rel, subj, obj, ctx, gap, weight))
    return out


def _best_cue(gap, cue_list):
    best = None
    for pattern, rel, weight in cue_list:
        match = pattern.search(gap)
        if not match:
            continue
        score = (weight, -match.start())
        if best is None or score > best[0]:
            best = (score, rel, weight)
    return (best[1], best[2]) if best else None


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
        out.append(_edge("supports", candidates[0], claim, ctx,
                         _gap(ctx["sentence"], candidates[0], claim, ctx["s_start"]), 0.7))
    return out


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
        "attribution": "cited_claim" if ctx["cited"] else "author_claim",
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
    """One subject per (relation, object, paragraph) - the most specific one."""
    best = {}
    for edge in edges:
        key = (edge["type"], edge["object"]["canonical"], edge["paragraph_id"])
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
                    "attribution": "author_claim",
                    "confidence": 0.6,
                    "contrast_cue": contrast.group(0),
                })
    return out
