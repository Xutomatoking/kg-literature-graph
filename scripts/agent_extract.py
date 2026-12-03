#!/usr/bin/env python3
"""Agent-assisted extraction: validate agent candidates and merge them into the graph.

The agent never writes ``graph.json``, ``result.json`` or ``queries.json``. It only
produces a JSON list of candidate relations (format in SKILL.md). This program (or
``kg.py run --candidates``) locates every quote, enforces schema/role rules, merges
accepted edges, and writes the final graph plus a validation report.

Standalone use (writes the merged graph in place and keeps a backup):

    python3 scripts/agent_extract.py --candidates candidates.json \
        --input examples/case_demo --graph out/graph.json --out out

For result.json / queries.json to point at the merged graph, prefer the one-shot
pipeline, which runs extraction, merge, queries, validation and result together:

    python3 scripts/kg.py run --input <case> --out <out> --candidates candidates.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kgcore import discovery  # noqa: E402
from kgcore.extract import ENTITY_TYPES  # noqa: E402
from kgcore.relations import REL_TYPES  # noqa: E402


def short(text, n=8):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:n]


def norm(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def grounded(name, text):
    low = text.lower()
    if (name or "").lower() in low:
        return True
    toks = [t for t in re.split(r"[^a-z0-9]+", (name or "").lower()) if len(t) >= 3]
    if not toks:
        return False
    return sum(1 for t in toks if t in low) / len(toks) >= 0.7


def merge(corpus, graph, candidates):
    """Validate candidates against corpus text and merge accepted ones into graph.

    Returns (graph, report). graph is mutated in place; report has counts and
    rejection reasons. No file is written here.
    """
    texts = {(d["source_id"], p["paragraph_id"]): (p["text"], p.get("section", ""))
             for d in corpus["documents"] for p in d["paragraphs"]}
    node_index = {(n["type"], (n["canonical"] or "").lower()): n["id"] for n in graph["nodes"]}
    existing = {(e["type"], e["source_id"], e["paragraph_id"],
                 norm(e["subject_label"]), norm(e["object_label"])) for e in graph["edges"]}

    accepted, rejected = [], []
    for c in candidates:
        key = (c.get("source_id"), c.get("paragraph_id"))
        if key not in texts:
            rejected.append((c, "unknown_paragraph"))
            continue
        text, section = texts[key]
        quote = c.get("quote") or ""
        pos = text.find(quote) if quote else -1
        if pos < 0:
            rejected.append((c, "quote_not_found"))
            continue
        rtype = c.get("relation")
        if rtype not in REL_TYPES:
            rejected.append((c, "unknown_relation"))
            continue
        st, ot = c.get("subject_type"), c.get("object_type")
        if st not in ENTITY_TYPES or ot not in ENTITY_TYPES:
            rejected.append((c, "unknown_entity_type"))
            continue
        allowed = REL_TYPES[rtype]
        if st not in allowed["subject"] or ot not in allowed["object"]:
            rejected.append((c, "type_not_allowed"))
            continue
        if norm(c["subject"]) == norm(c["object"]) and st == ot:
            rejected.append((c, "self_loop"))
            continue
        if not (rtype == "uses" and st == "Method") and not grounded(c["subject"], text):
            rejected.append((c, "subject_not_grounded"))
            continue
        if not grounded(c["object"], text):
            rejected.append((c, "object_not_grounded"))
            continue
        if rtype == "uses" and st == "Method" and not re.search(
                r"(prepar|synthes|observ|explor|measur|characteri|evaluat|analys|casting|"
                r"microscop|diffract|test|screening|deposition|investigat|determin|"
                r"deconvolut|assess|monitor|examin)", c["subject"], re.I):
            rejected.append((c, "uses_subject_not_process"))
            continue
        if rtype == "has_metric" and re.search(
                r"(cycling life|cycling stability|critical current density|retention|cyclability)",
                c["object"], re.I) and st == "Sample" and not re.search(
                r"(cell|battery)", c["subject"], re.I):
            rejected.append((c, "battery_metric_needs_full_cell"))
            continue
        if rtype == "supports" and re.search(r"(microscop|observ|monitor)", c["subject"], re.I) \
                and not re.search(r"(dendrit|uniform|suppress|inhibit|homogeneous|morpholog|"
                                  r"deposit|show|reveal|indicate|confirm)", c["quote"], re.I):
            rejected.append((c, "monitoring_not_evidence"))
            continue
        if rtype == "has_metric" and "%" in (c.get("value") or "") \
                and re.search(r"\bx\s*=\s*\d", c["quote"]) and not c.get("condition"):
            rejected.append((c, "fraction_needs_composition"))
            continue
        dup = (rtype, key[0], key[1], norm(c["subject"]), norm(c["object"]))
        if dup in existing:
            rejected.append((c, "duplicate_existing"))
            continue
        existing.add(dup)
        accepted.append({**c, "char_start": pos, "char_end": pos + len(quote), "section": section})

    for c in accepted:
        for side in ("subject", "object"):
            kind, canon = c[side + "_type"], c[side]
            if node_index.get((kind, canon.lower())):
                continue
            nid = "AGENT:%s:%s" % (kind[:3].upper(), short(kind + "|" + canon.lower()))
            graph["nodes"].append({
                "id": nid, "type": kind, "canonical": canon,
                "scope": "instance" if kind in ("Sample", "Claim") else "class",
                "surface_forms": [canon], "source_ids": [c["source_id"]],
                "n_mentions": 1, "origin": "agent_extract",
                "sources": [{"source_id": c["source_id"], "paragraph_id": c["paragraph_id"],
                             "section": c["section"], "char_start": c["char_start"],
                             "char_end": c["char_end"], "quote": c["quote"]}],
            })
            node_index[(kind, canon.lower())] = nid

    for c in accepted:
        sid = node_index[(c["subject_type"], c["subject"].lower())]
        oid = node_index[(c["object_type"], c["object"].lower())]
        graph["edges"].append({
            "id": "E:%s:%s" % (c["relation"], short(c["relation"] + str(sid) + str(oid) + c["paragraph_id"])),
            "type": c["relation"], "subject_id": sid, "object_id": oid,
            "subject_label": c["subject"], "object_label": c["object"],
            "source_id": c["source_id"], "paragraph_id": c["paragraph_id"],
            "section": c["section"], "aspect": c.get("aspect") or c.get("metric") or "general",
            "char_start": c["char_start"], "char_end": c["char_end"], "quote": c["quote"],
            "evidence_strength": "direct", "attribution": "unknown",
            "attribution_basis": "unresolved", "attribution_source": None,
            "condition": c.get("condition"), "polarity": "positive",
            "cue": "agent_extract", "confidence": 0.8,
            "metric_value": c.get("value"), "direction": c.get("direction"),
        })

    reasons = {}
    for _, reason in rejected:
        reasons[reason] = reasons.get(reason, 0) + 1
    by_type = {}
    for c in accepted:
        by_type[c["relation"]] = by_type.get(c["relation"], 0) + 1
    report = {"candidates": len(candidates), "accepted": len(accepted),
              "rejected": len(rejected), "reasons": reasons,
              "accepted_by_type": by_type,
              "rejected_items": [{"reason": reason, "type": c.get("relation"),
                                  "subject": c.get("subject"), "object": c.get("object")}
                                 for c, reason in rejected]}
    return graph, report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--graph", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    corpus = discovery.discover(args.input)
    graph = json.load(open(args.graph, encoding="utf-8"))
    candidates = json.load(open(args.candidates, encoding="utf-8"))
    shutil.copyfile(args.graph, os.path.join(args.out, "graph_base.json"))
    graph, report = merge(corpus, graph, candidates)
    os.makedirs(args.out, exist_ok=True)
    with open(args.graph, "w", encoding="utf-8") as fh:
        json.dump(graph, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(args.out, "agent_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))
    if report["accepted"] == 0:
        print("note: no agent edge accepted; graph.json stays the deterministic graph", file=sys.stderr)


if __name__ == "__main__":
    main()
