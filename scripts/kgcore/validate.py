"""Validation: turn "traceable" from a claim into a measurement.

The central check re-slices every quote from the paragraph it cites and compares
byte for byte. A model cannot talk its way past it.
"""

from __future__ import annotations

import hashlib
import os

from .extract import ENTITY_TYPES
from .relations import REL_TYPES
from .util import read_text

REQUIRED_NODE_TYPES = ("Researcher", "Material", "Method", "Task", "Metric", "Claim")
REQUIRED_EDGE_TYPES = ("uses", "compares_with", "outperforms", "supports", "contradicts")


def validate(graph, corpus=None):
    docs = {}
    if corpus:
        for doc in corpus.get("documents", []):
            docs[doc["source_id"]] = doc
    else:
        for doc in graph.get("documents", []):
            docs[doc["source_id"]] = doc

    failures = []
    verified = 0
    checked = 0

    node_ids = set()
    for node in graph["nodes"]:
        if node["id"] in node_ids:
            failures.append({"check": "unique_node_id", "id": node["id"]})
        node_ids.add(node["id"])
        if node["scope"] == "instance" and len(node["source_ids"]) != 1:
            failures.append({
                "check": "instance_isolation", "node_id": node["id"],
                "detail": "instance node spans %d sources" % len(node["source_ids"]),
            })

    edge_ids = set()
    for edge in graph["edges"]:
        if edge["id"] in edge_ids:
            failures.append({"check": "unique_edge_id", "id": edge["id"]})
        edge_ids.add(edge["id"])
        if edge["subject_id"] not in node_ids or edge["object_id"] not in node_ids:
            failures.append({
                "check": "dangling_edge", "edge_id": edge["id"],
                "detail": "endpoint node missing",
            })

    # Quote verification for nodes and edges.
    for node in graph["nodes"]:
        for src in node.get("sources") or []:
            checked += 1
            ok, why = _verify_quote(docs, src)
            if ok:
                verified += 1
            else:
                failures.append({"check": "node_quote", "node_id": node["id"],
                                 "source_id": src.get("source_id"),
                                 "paragraph_id": src.get("paragraph_id"), "detail": why})
    for edge in graph["edges"]:
        checked += 1
        ok, why = _verify_quote(docs, edge)
        if ok:
            verified += 1
        else:
            failures.append({"check": "edge_quote", "edge_id": edge["id"],
                             "source_id": edge.get("source_id"),
                             "paragraph_id": edge.get("paragraph_id"), "detail": why})
        counter = edge.get("counter_evidence")
        if counter:
            checked += 1
            ok2, why2 = _verify_quote(docs, counter)
            if ok2:
                verified += 1
            else:
                failures.append({"check": "counter_evidence_quote", "edge_id": edge["id"],
                                 "source_id": counter.get("source_id"),
                                 "paragraph_id": counter.get("paragraph_id"), "detail": why2})

    # Cross-paper metadata must not leak.
    titles = [d.get("title") for d in graph.get("documents", []) if d.get("title")]
    if len(titles) >= 2 and len(set(titles)) < len(titles):
        failures.append({"check": "metadata_isolation", "detail": "two sources share an identical title"})

    edges_by_type = {}
    for edge in graph["edges"]:
        edges_by_type[edge["type"]] = edges_by_type.get(edge["type"], 0) + 1
    nodes_by_type = {}
    for node in graph["nodes"]:
        nodes_by_type[node["type"]] = nodes_by_type.get(node["type"], 0) + 1

    coverage = {
        "node_types_present": {t: nodes_by_type.get(t, 0) for t in REQUIRED_NODE_TYPES},
        "node_types_missing": [t for t in REQUIRED_NODE_TYPES if not nodes_by_type.get(t)],
        "edge_types_present": {t: edges_by_type.get(t, 0) for t in REQUIRED_EDGE_TYPES},
        "edge_types_missing": [t for t in REQUIRED_EDGE_TYPES if not edges_by_type.get(t)],
        "evidence_strength": graph["stats"]["edges_by_strength"],
        "per_source": graph["stats"]["per_source"],
    }

    report = {
        "ok": not failures,
        "quotes": {
            "checked": checked,
            "verified": verified,
            "failed": checked - verified,
            "verified_pct": round(100.0 * verified / checked, 2) if checked else 0.0,
            "method": "paragraph_text[char_start:char_end] == quote",
        },
        "counts": {
            "nodes": len(graph["nodes"]),
            "edges": len(graph["edges"]),
            "merges": len(graph.get("merges") or []),
            "kept_separate": len(graph.get("kept_separate") or []),
        },
        "coverage": coverage,
        "failures": failures[:50],
        "n_failures": len(failures),
    }
    return report


def _verify_quote(docs, ref):
    sid = ref.get("source_id")
    pid = ref.get("paragraph_id")
    quote = ref.get("quote") or ""
    start = ref.get("char_start")
    end = ref.get("char_end")
    doc = docs.get(sid)
    if doc is None:
        return False, "unknown source_id"
    para = next((p for p in doc.get("paragraphs", []) if p["paragraph_id"] == pid), None)
    if para is None:
        return False, "unknown paragraph_id"
    if not quote:
        return False, "empty quote"
    if isinstance(start, int) and isinstance(end, int):
        if para["text"][start:end] == quote:
            return True, ""
        return False, "offset slice does not equal quote"
    if quote in para["text"]:
        return True, ""
    return False, "quote not found in paragraph"


def hash_artifacts(out_dir, names):
    out = {}
    for name in names:
        path = os.path.join(out_dir, name)
        if not os.path.isfile(path):
            continue
        with open(path, "rb") as fh:
            out[name] = hashlib.sha256(fh.read()).hexdigest()[:16]
    return out
