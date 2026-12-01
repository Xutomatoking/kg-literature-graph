"""Graph assembly: mentions -> nodes -> edges, with provenance computed by slicing.

The builder is byte-deterministic: no timestamps, no randomness, sorted
iteration everywhere. Two runs over the same input produce identical files,
which is what makes the "rerun and compare" claim in the report honest.
"""

from __future__ import annotations

from . import domains, extract, relations
from .align import build_nodes
from .extract import ENTITY_TYPES
from .util import find_spans, make_id, norm_space, short_hash

EXTRA_TYPES = {}  # Paper lives in the shared registry (extract.ENTITY_TYPES)

AUTHORED_BY = {"zh": "撰写", "subject": ("Researcher",), "object": ("Paper",)}


def build(corpus: dict, options: dict) -> dict:
    docs = corpus["documents"]
    warnings = list(corpus.get("warnings") or [])
    options = options or {}

    domain = domains.detect_domain(corpus)
    extra_cues = domains.cues_for(domain["name"])

    mentions = []
    identifiers = extract.collect_identifiers(docs)
    for doc in docs:
        _ensure_metadata_paragraph(doc)
        doc_mentions = extract.extract_document(doc, identifiers)
        doc_mentions.extend(_paper_mention(doc))
        mentions.extend(doc_mentions)

    nodes, merges, kept = build_nodes(mentions, docs)
    _add_paper_nodes(nodes, docs)

    index = {}
    for nid, node in nodes.items():
        for men in [m for m in mentions if m["type"] == node["type"] and m["canonical"] == node["canonical"]]:
            if node["scope"] == "instance":
                index[(men["type"], men["canonical"], men["source_id"])] = nid
            else:
                index[(men["type"], men["canonical"], None)] = nid

    edges = []
    for doc in docs:
        doc_mentions = [m for m in mentions if m["source_id"] == doc["source_id"]]
        rels = relations.extract_relations(doc, doc_mentions, extra_cues)
        edges.extend(_materialise(rels, index, nodes, doc))
        edges.extend(_authored_edges(doc, nodes, index))
        edges.extend(_instance_edges(doc, doc_mentions, index, nodes))

    edges = _dedupe_edges(edges)
    edges = [e for e in edges if e]

    graph = {
        "schema_version": "kg-1.0",
        "case_id": corpus.get("case_id") or "",
        "documents": [_doc_summary(d) for d in docs],
        "nodes": [nodes[k] for k in sorted(nodes)],
        "edges": sorted(edges, key=lambda e: (e["type"], e["subject_id"], e["object_id"], e["paragraph_id"])),
        "merges": merges,
        "kept_separate": kept,
        "domain": domain,
        "stats": {},
        "warnings": warnings,
        "policy": {
            "merge_scope": "concept types merge across sources with recorded basis; instance types never merge",
            "edge_assertion": "both arguments + a directional cue in the same sentence",
            "evidence": "quote sliced from paragraph text; offsets machine-verified",
            "attribution": "cited_claim marks statements attributed to other work",
        },
    }

    conflicts = _conflict_edges(graph, nodes)
    if conflicts:
        graph["edges"] = sorted(edges + conflicts,
                                key=lambda e: (e["type"], e["subject_id"], e["object_id"], e["paragraph_id"]))
    graph["stats"] = _stats(nodes, graph["edges"], docs)
    graph["comparisons"] = _comparisons(graph)
    return graph


def _value_near(quote, metric):
    import re
    pattern = r"(\d+(?:\.\d+)?)\s*(?:%|mAh\s*g|mA\s*g|S\s*cm|nm|\u00b0C)?"
    low = quote.lower()
    idx = low.find(metric.lower())
    window = quote[max(0, idx - 60): idx + 120] if idx >= 0 else quote
    match = re.search(pattern, window)
    return match.group(0).strip() if match else None


def _comparisons(graph):
    """One verdict per metric reported by both papers.

    Across two independent papers the samples and conditions differ, so the
    default is ``incomparable`` with the reason named. Values are never pooled,
    and a differing number alone is never called a contradiction.
    """
    metrics = {n["id"]: n for n in graph["nodes"] if n["type"] == "Metric"}
    per_metric = {}
    for edge in graph["edges"]:
        if edge["type"] != "has_metric":
            continue
        per_metric.setdefault(edge["object_id"], {}).setdefault(edge["source_id"], []).append(edge)

    out = []
    for metric_id, by_source in sorted(per_metric.items()):
        if len(by_source) < 2:
            continue
        rows = []
        for source_id, edges in sorted(by_source.items()):
            best = max(edges, key=lambda e: e["confidence"])
            rows.append({
                "source_id": source_id,
                "paragraph_id": best["paragraph_id"],
                "quote": best["quote"],
                "condition": best["condition"],
                "value_text": _value_near(best["quote"], metrics[metric_id]["canonical"]),
            })
        conditions = {r["condition"] for r in rows if r["condition"]}
        values = {r["value_text"] for r in rows if r["value_text"]}
        if len(conditions) > 1:
            verdict, reason = "incomparable", "different stated test conditions across papers"
        elif len(values) > 1:
            verdict, reason = "incomparable", "different sample instances; the numbers are not pooled"
        else:
            verdict, reason = "comparable", "same metric and same stated condition; values agree"
        out.append({
            "metric": metrics[metric_id]["canonical"],
            "per_paper": rows,
            "verdict": verdict,
            "reason": reason,
        })
    return out


def _ensure_metadata_paragraph(doc):
    if any(p["paragraph_id"] == "__metadata__" for p in doc["paragraphs"]):
        return
    title = norm_space(doc.get("title") or "")
    authors = doc.get("authors") or []
    text = norm_space(" ".join(x for x in [title] if x))
    if authors:
        text = norm_space(text + " " + "; ".join(authors))
    if not text:
        return
    doc["paragraphs"].insert(0, {
        "paragraph_id": "__metadata__",
        "section": "document metadata",
        "order": 0,
        "text": text,
        "kind": "metadata",
        "pid_source": "derived",
    })
    doc["n_paragraphs"] = len(doc["paragraphs"])


def _paper_mention(doc):
    para = next((p for p in doc["paragraphs"] if p["paragraph_id"] == "__metadata__"), None)
    if not para:
        return []
    title = norm_space(doc.get("title") or "")
    if not title:
        title = doc["source_id"]
    span = find_spans(para["text"], title)
    start, end = span[0] if span else (0, min(len(para["text"]), len(title)))
    return [{
        "type": "Paper",
        "surface": para["text"][start:end],
        "canonical": doc["source_id"],
        "source_id": doc["source_id"],
        "paragraph_id": "__metadata__",
        "section": "document metadata",
        "start": start,
        "end": end,
        "sentence": 0,
    }]


def _add_paper_nodes(nodes, docs):
    for doc in docs:
        nid = make_id("PAPER", doc["source_id"])
        para = next((p for p in doc["paragraphs"] if p["paragraph_id"] == "__metadata__"), None)
        title = norm_space(doc.get("title") or "") or doc["source_id"]
        sources = []
        if para:
            span = find_spans(para["text"], title)
            start, end = span[0] if span else (0, min(len(para["text"]), len(title)))
            sources.append({
                "source_id": doc["source_id"],
                "paragraph_id": "__metadata__",
                "section": "document metadata",
                "char_start": start,
                "char_end": end,
                "quote": para["text"][start:end],
            })
        nodes[nid] = {
            "id": nid,
            "type": "Paper",
            "canonical": doc["source_id"],
            "scope": "concept",
            "surface_forms": [title],
            "source_ids": [doc["source_id"]],
            "n_mentions": 1,
            "title": title,
            "doi": doc.get("doi"),
            "authors": doc.get("authors") or [],
            "year": doc.get("year"),
            "license": doc.get("license") or "",
            "sources": sources,
        }


def _materialise(rels, index, nodes, doc):
    out = []
    for rel in rels:
        subj = _lookup(rel["subject"], index, nodes)
        obj = _lookup(rel["object"], index, nodes)
        if not subj or not obj or subj == obj:
            continue
        para = next(p for p in doc["paragraphs"] if p["paragraph_id"] == rel["paragraph_id"])
        start, end = rel["start"], rel["end"]
        if end - start > 320:
            end = min(len(para["text"]), start + 320)
        edge = {
            "id": "E:%s:%s" % (rel["type"], short_hash("%s|%s|%s|%s" % (
                rel["type"], subj, obj, rel["paragraph_id"]))),
            "type": rel["type"],
            "subject_id": subj,
            "object_id": obj,
            "subject_label": nodes[subj]["canonical"] if subj in nodes else "",
            "object_label": nodes[obj]["canonical"] if obj in nodes else "",
            "source_id": rel["source_id"],
            "paragraph_id": rel["paragraph_id"],
            "section": rel.get("section", ""),
            "char_start": start,
            "char_end": end,
            "quote": para["text"][start:end],
            "evidence_strength": rel["evidence_strength"],
            "attribution": rel["attribution"],
            "condition": rel.get("condition"),
            "polarity": rel.get("polarity", "positive"),
            "cue": rel.get("cue", "").strip(),
            "confidence": rel["confidence"],
        }
        out.append(_slim(edge))
    return out


def _slim(edge):
    """Keep the quote an exact substring: shrink the span, never append an ellipsis."""
    span = edge["char_end"] - edge["char_start"]
    if span > 300:
        edge["char_end"] = edge["char_start"] + 300
        edge["quote"] = edge["quote"][:300]
    return edge


def _conflict_edges(graph, nodes):
    """Materialise cross-paper contradictions with evidence from both papers."""
    conflicts = relations.find_cross_paper_conflicts(graph, nodes)
    out = []
    for item in conflicts:
        a, b = item["subject"], item["object"]
        if a["id"] not in nodes or b["id"] not in nodes:
            continue
        first = (a.get("sources") or [None])[0]
        second = (b.get("sources") or [None])[0]
        if not first or not second:
            continue
        edge = {
            "id": "E:contradicts:%s" % short_hash("%s|%s" % (a["id"], b["id"])),
            "type": "contradicts",
            "subject_id": a["id"],
            "object_id": b["id"],
            "subject_label": nodes[a["id"]]["canonical"][:120],
            "object_label": nodes[b["id"]]["canonical"][:120],
            "source_id": first["source_id"],
            "paragraph_id": first["paragraph_id"],
            "section": first.get("section", ""),
            "char_start": first["char_start"],
            "char_end": first["char_end"],
            "quote": first["quote"],
            "evidence_strength": item["evidence_strength"],
            "attribution": item["attribution"],
            "condition": None,
            "polarity": "negative",
            "cue": item.get("contrast_cue", ""),
            "confidence": item["confidence"],
            "derivation": item["derivation"],
            "metric": item.get("metric"),
            "counter_evidence": {
                "source_id": second["source_id"],
                "paragraph_id": second["paragraph_id"],
                "char_start": second["char_start"],
                "char_end": second["char_end"],
                "quote": second["quote"],
            },
        }
        out.append(edge)
    return out


def _authored_edges(doc, nodes, index):
    out = []
    paper_id = make_id("PAPER", doc["source_id"])
    para = next((p for p in doc["paragraphs"] if p["paragraph_id"] == "__metadata__"), None)
    if not para or paper_id not in nodes:
        return out
    for author in doc.get("authors") or []:
        spans = find_spans(para["text"], author)
        if not spans:
            continue
        rid = index.get(("Researcher", author.lower(), None))
        if not rid:
            continue
        start, end = spans[0]
        out.append(_slim({
            "id": "E:authored_by:%s" % short_hash("%s|%s" % (rid, paper_id)),
            "type": "authored_by",
            "subject_id": rid,
            "object_id": paper_id,
            "subject_label": nodes[rid]["canonical"],
            "object_label": doc["source_id"],
            "source_id": doc["source_id"],
            "paragraph_id": "__metadata__",
            "section": "document metadata",
            "char_start": start,
            "char_end": end,
            "quote": para["text"][start:end],
            "evidence_strength": "direct",
            "attribution": "metadata",
            "condition": None,
            "polarity": "positive",
            "cue": "",
            "confidence": 0.99,
        }))
    return out


def _instance_edges(doc, mentions, index, nodes):
    """Sample -> Material only when the sample's own wording carries the material."""
    out = []
    by_para = {}
    for men in mentions:
        by_para.setdefault(men["paragraph_id"], []).append(men)
    for para in doc.get("paragraphs", []):
        local = sorted(by_para.get(para["paragraph_id"], []), key=lambda m: m["start"])
        for sample in [m for m in local if m["type"] == "Sample"]:
            # the material is the head noun of the specimen name: "Si@N-doped carbon"
            # is a carbon, not an N-doped modifier; "[BMIM][PF6]-derived carbon" is
            # carbon, not PF6.
            head = sample["surface"].lower().rstrip(".,;:)").split()[-1] if sample["surface"].strip() else ""
            candidates = []
            for mat in local:
                if mat["type"] != "Material":
                    continue
                if abs(mat["start"] - sample["start"]) > 80:
                    continue
                needle = mat["surface"].lower()
                if needle not in sample["surface"].lower():
                    continue
                if needle not in head:
                    continue
                candidates.append((abs(mat["start"] - sample["start"]), mat))
            if not candidates:
                continue
            # one instance link per sample: the nearest material, not every material in the sentence
            _distance, mat = min(candidates, key=lambda item: item[0])
            sid = index.get(("Sample", sample["canonical"], sample["source_id"]))
            mid = index.get(("Material", mat["canonical"], None))
            if sid and mid:
                out.append({
                    "id": "E:instance_of:%s" % short_hash("%s|%s|%s" % (sid, mid, para["paragraph_id"])),
                    "type": "instance_of",
                    "subject_id": sid,
                    "object_id": mid,
                    "subject_label": nodes[sid]["canonical"],
                    "object_label": nodes[mid]["canonical"],
                    "source_id": doc["source_id"],
                    "paragraph_id": para["paragraph_id"],
                    "section": para.get("section", ""),
                    "char_start": sample["start"],
                    "char_end": sample["end"],
                    "quote": para["text"][sample["start"]:sample["end"]],
                    "evidence_strength": "direct",
                    "attribution": "author_claim",
                    "condition": None,
                    "polarity": "positive",
                    "cue": "",
                    "confidence": 0.7,
                })
    return out


def _lookup(men, index, nodes):
    scope = ENTITY_TYPES[men["type"]]["scope"]
    key = (men["type"], men["canonical"], men["source_id"] if scope == "instance" else None)
    return index.get(key)


def _dedupe_edges(edges):
    seen = {}
    for edge in edges:
        # instance links are a property of the pair, not of one paragraph:
        # keep a single edge even when the sample recurs across sections
        paragraph_key = "" if edge["type"] == "instance_of" else edge["paragraph_id"]
        key = (edge["type"], edge["subject_id"], edge["object_id"], paragraph_key)
        prev = seen.get(key)
        if prev is None or edge["confidence"] > prev["confidence"]:
            seen[key] = edge
    return list(seen.values())


def _doc_summary(doc):
    return {
        "source_id": doc["source_id"],
        "title": doc.get("title") or "",
        "doi": doc.get("doi"),
        "authors": doc.get("authors") or [],
        "year": doc.get("year"),
        "license": doc.get("license") or "",
        "file": doc.get("file"),
        "format": doc.get("format"),
        "role": doc.get("role"),
        "n_paragraphs": doc.get("n_paragraphs"),
        "has_explicit_pids": doc.get("has_explicit_pids"),
    }


def _stats(nodes, edges, docs):
    by_type = {}
    for node in nodes.values():
        by_type[node["type"]] = by_type.get(node["type"], 0) + 1
    edge_by_type = {}
    for edge in edges:
        edge_by_type[edge["type"]] = edge_by_type.get(edge["type"], 0) + 1
    strength = {}
    for edge in edges:
        strength[edge["evidence_strength"]] = strength.get(edge["evidence_strength"], 0) + 1
    per_source = {}
    for doc in docs:
        sid = doc["source_id"]
        per_source[sid] = {
            "nodes": sum(1 for n in nodes.values() if sid in n["source_ids"]),
            "edges": sum(1 for e in edges if e["source_id"] == sid),
        }
    return {
        "n_documents": len(docs),
        "n_nodes": len(nodes),
        "n_edges": len(edges),
        "nodes_by_type": dict(sorted(by_type.items())),
        "edges_by_type": dict(sorted(edge_by_type.items())),
        "edges_by_strength": dict(sorted(strength.items())),
        "per_source": per_source,
    }
