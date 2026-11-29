"""Query engine: every query is *executed* against the graph and returns the
subgraph it touched plus the paragraph-level evidence behind each step.

The three built-in queries are chosen to be answerable only by a graph that
keeps cross-paper identity straight (shared concepts vs isolated instances).
"""

from __future__ import annotations

from .util import truncate


def run_query(graph, spec):
    kind = spec.get("kind") or spec.get("query") or ""
    if kind in ("shared_methods", "cross_paper_methods"):
        return _shared_methods(graph, spec)
    if kind in ("material_identity", "same_material"):
        return _material_identity(graph, spec)
    if kind in ("comparable_claims", "conflicts"):
        return _comparable_claims(graph, spec)
    if kind in ("evidence_for", "trace"):
        return _evidence_for(graph, spec)
    if kind in ("entity", "lookup"):
        return _entity_lookup(graph, spec)
    if kind == "neighbors":
        return _neighbors(graph, spec)
    return _unsupported(graph, spec)


def default_queries(graph):
    return [
        {"id": "Q1", "kind": "shared_methods", "question": "两篇论文共享哪些方法，各自证据在哪？",
         "question_en": "Which methods are shared by both papers, and where is each evidenced?"},
        {"id": "Q2", "kind": "material_identity", "question": "两篇论文中的材料是否同一对象，能否合并？",
         "question_en": "Do the two papers study the same material object, and may the nodes be merged?"},
        {"id": "Q3", "kind": "comparable_claims", "question": "跨篇结论是否可比，哪些存在冲突或不可比？",
         "question_en": "Are the cross-paper claims comparable, and where do they conflict?"},
    ]


def _shared_methods(graph, spec):
    methods = [n for n in graph["nodes"] if n["type"] == "Method"]
    shared = [n for n in methods if len(n["source_ids"]) >= 2]
    result = []
    for node in sorted(shared, key=lambda n: n["canonical"]):
        evidence = []
        for src in node["source_ids"]:
            edge = _first_edge(graph, node["id"], src, ("uses", "measures"))
            evidence.append({
                "source_id": src,
                "paragraph_id": edge["paragraph_id"] if edge else node["sources"][0]["paragraph_id"],
                "quote": edge["quote"] if edge else _quote_for(node, src),
                "via": "edge:%s" % edge["id"] if edge else "node_mention",
            })
        result.append({
            "method": node["canonical"],
            "node_id": node["id"],
            "surface_forms": node["surface_forms"],
            "papers": node["source_ids"],
            "evidence": evidence,
            "merge_basis": _basis_for(graph, node["id"]),
        })
    return {
        "query_id": spec.get("id", "Q1"),
        "kind": "shared_methods",
        "question": spec.get("question"),
        "question_en": spec.get("question_en"),
        "executed": True,
        "result": {
            "n_shared_methods": len(result),
            "shared_methods": result,
            "n_methods_total": len(methods),
        },
        "evidence": [e for row in result for e in row["evidence"]],
        "undetermined": [],
        "limitations": [
            "shared method vocabulary is not evidence that the two papers used identical instruments, settings or samples",
        ],
    }


def _material_identity(graph, spec):
    materials = [n for n in graph["nodes"] if n["type"] == "Material"]
    samples = [n for n in graph["nodes"] if n["type"] == "Sample"]
    shared = [n for n in materials if len(n["source_ids"]) >= 2]
    rows = []
    for node in sorted(shared, key=lambda n: n["canonical"]):
        instances = {}
        for smp in samples:
            for edge in graph["edges"]:
                if edge["type"] == "instance_of" and edge["subject_id"] == smp["id"] and edge["object_id"] == node["id"]:
                    instances.setdefault(smp["source_ids"][0], []).append(smp["canonical"])
        rows.append({
            "material_class": node["canonical"],
            "node_id": node["id"],
            "papers": node["source_ids"],
            "same_physical_object": False,
            "decision": "merge_class_only",
            "reason": "same material class, but each paper reports its own samples/conditions; values are not pooled",
            "per_paper_instances": instances,
            "evidence": node["sources"][:2],
        })
    do_not_merge = [
        row for row in graph.get("kept_separate", []) if row.get("rule") == "INSTANCE_ISOLATION"
    ]
    return {
        "query_id": spec.get("id", "Q2"),
        "kind": "material_identity",
        "question": spec.get("question"),
        "question_en": spec.get("question_en"),
        "executed": True,
        "result": {
            "n_shared_classes": len(rows),
            "shared_classes": rows,
            "do_not_merge": do_not_merge,
            "answer": ("材料类可以共享一个节点；两篇论文各自的样品/条件必须保持独立，"
                       "因此不能把两篇的数值合并成一个结论。" if rows else "未发现跨篇共享材料类。"),
            "answer_en": ("The material class may share a node; per-paper samples and conditions stay distinct, "
                          "so their values must not be pooled into one conclusion." if rows else
                          "No shared material class was found across the papers."),
        },
        "evidence": [e for row in rows for e in row["evidence"]],
        "undetermined": do_not_merge,
        "limitations": [
            "sample identity is decided from surface wording; a paper that renames its sample without a cue is kept separate",
        ],
    }


def _comparable_claims(graph, spec):
    claims = [n for n in graph["nodes"] if n["type"] == "Claim"]
    metrics = [n for n in graph["nodes"] if n["type"] == "Metric"]
    by_source = {}
    for claim in claims:
        by_source.setdefault(claim["source_ids"][0], []).append(claim["canonical"])

    metric_rows = []
    for metric in sorted(metrics, key=lambda n: n["canonical"]):
        if len(metric["source_ids"]) < 2:
            continue
        per_paper = {}
        for edge in graph["edges"]:
            if edge["type"] != "measures" or edge["object_id"] != metric["id"]:
                continue
            bucket = per_paper.setdefault(edge["source_id"], [])
            bucket.append({
                "value_text": _value_near(edge["quote"], metric["canonical"]),
                "condition": edge["condition"],
                "paragraph_id": edge["paragraph_id"],
                "quote": truncate(edge["quote"], 220),
            })
        if len(per_paper) >= 2:
            conditions = {k: sorted({r["condition"] for r in v if r["condition"]}) for k, v in per_paper.items()}
            metric_rows.append({
                "metric": metric["canonical"],
                "per_paper": per_paper,
                "conditions": conditions,
                "comparable": False,
                "reason": "different samples and/or test conditions; the numbers are not directly comparable",
            })

    return {
        "query_id": spec.get("id", "Q3"),
        "kind": "comparable_claims",
        "question": spec.get("question"),
        "question_en": spec.get("question_en"),
        "executed": True,
        "result": {
            "claims_by_paper": {k: len(v) for k, v in by_source.items()},
            "metrics_seen_in_both": metric_rows,
            "answer": ("两篇论文在同一指标上的数值来自不同样品与测试条件，不能合并为一个结论；"
                       "可比较的只是【同一方法/同一指标】这一层，不是数值层。" if metric_rows else
                       "未发现两篇都测量且可并置的指标。"),
            "answer_en": ("Values for the same metric come from different samples and test conditions and are not "
                          "pooled; only the method/metric layer is shared, not the numbers." if metric_rows else
                          "No metric measured in both papers could be aligned."),
        },
        "evidence": [{"source_id": sid, **row} for row in metric_rows for sid, rows in row["per_paper"].items() for row in rows],
        "undetermined": metric_rows,
        "limitations": [
            "values are only reported when the number and the metric occur in the same sentence",
            "a paper that reports a metric in a table cell without a sentence is not captured",
        ],
    }


def _evidence_for(graph, spec):
    edge_id = spec.get("edge_id")
    edge = next((e for e in graph["edges"] if e["id"] == edge_id), None)
    if not edge:
        return _unsupported(graph, spec, reason="edge id not found")
    return {
        "query_id": spec.get("id", "Q"),
        "kind": "evidence_for",
        "question": spec.get("question") or ("关系 %s 的证据是什么？" % edge_id),
        "executed": True,
        "result": {"edge": edge},
        "evidence": [{
            "source_id": edge["source_id"],
            "paragraph_id": edge["paragraph_id"],
            "quote": edge["quote"],
            "char_start": edge["char_start"],
            "char_end": edge["char_end"],
        }],
        "undetermined": [],
        "limitations": [],
    }


def _entity_lookup(graph, spec):
    needle = (spec.get("text") or spec.get("entity") or "").strip().lower()
    hits = []
    for node in graph["nodes"]:
        forms = [node["canonical"]] + list(node.get("surface_forms") or [])
        if any(needle == f.lower() or needle in f.lower() for f in forms):
            hits.append(node)
    return {
        "query_id": spec.get("id", "Q"),
        "kind": "entity",
        "question": spec.get("question") or ("实体 '%s' 出现在哪里？" % needle),
        "executed": True,
        "result": {"n_hits": len(hits), "nodes": hits},
        "evidence": [s for n in hits for s in (n.get("sources") or [])[:2]],
        "undetermined": [] if hits else [{"reason": "no node matched", "text": needle}],
        "limitations": [],
    }


def _neighbors(graph, spec):
    nid = spec.get("node_id")
    out = [e for e in graph["edges"] if e["subject_id"] == nid or e["object_id"] == nid]
    return {
        "query_id": spec.get("id", "Q"),
        "kind": "neighbors",
        "question": spec.get("question") or ("与 %s 相连的关系有哪些？" % nid),
        "executed": True,
        "result": {"n_edges": len(out), "edges": out},
        "evidence": [{"source_id": e["source_id"], "paragraph_id": e["paragraph_id"], "quote": e["quote"]} for e in out],
        "undetermined": [] if out else [{"reason": "isolated node", "node_id": nid}],
        "limitations": [],
    }


def _unsupported(graph, spec, reason="unsupported query kind"):
    return {
        "query_id": spec.get("id", "Q"),
        "kind": spec.get("kind") or spec.get("query"),
        "question": spec.get("question"),
        "executed": False,
        "result": None,
        "evidence": [],
        "undetermined": [{"reason": reason}],
        "limitations": ["supported kinds: shared_methods, material_identity, comparable_claims, evidence_for, entity, neighbors"],
    }


def _first_edge(graph, node_id, source_id, types):
    for edge in graph["edges"]:
        if edge["source_id"] != source_id or edge["type"] not in types:
            continue
        if edge["subject_id"] == node_id or edge["object_id"] == node_id:
            return edge
    return None


def _quote_for(node, source_id):
    for src in node.get("sources") or []:
        if src["source_id"] == source_id:
            return src["quote"]
    return ""


def _basis_for(graph, node_id):
    for row in graph.get("merges", []):
        if row.get("node_id") == node_id:
            return row.get("basis")
    return None


def _value_near(quote, metric):
    import re
    pattern = r"(\d+(?:\.\d+)?)\s*(?:%|mAh\s*g|mA\s*g|S\s*cm|nm|\u00b0C)?"
    idx = quote.lower().find(metric.lower())
    window = quote[max(0, idx - 60): idx + 120] if idx >= 0 else quote
    m = re.search(pattern, window)
    return m.group(0).strip() if m else None
