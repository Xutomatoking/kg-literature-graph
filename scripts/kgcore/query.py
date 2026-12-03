"""Query engine: every query is *executed* against the graph and returns the
subgraph it touched plus the paragraph-level evidence behind each step.

The three built-in queries are chosen to be answerable only by a graph that
keeps cross-paper identity straight (shared concepts vs isolated instances).
"""

from __future__ import annotations

from .util import truncate, value_near


def run_query(graph, spec):
    """Execute one query and return a self-describing, replayable payload.

    Every payload carries the ``spec`` it was executed with, plus either
    ``executed: true`` with a result, or ``executed: false`` with a non-empty
    ``error``. A consumer with the delivered graph can therefore replay every
    query without reading this module.
    """
    kind = spec.get("kind") or spec.get("query") or ""
    if kind in ("shared_methods", "cross_paper_methods"):
        out = _shared_methods(graph, spec)
    elif kind in ("material_identity", "same_material"):
        out = _material_identity(graph, spec)
    elif kind in ("comparable_claims", "conflicts"):
        out = _comparable_claims(graph, spec)
    elif kind in ("evidence_for", "trace"):
        out = _evidence_for(graph, spec)
    elif kind in ("entity", "lookup"):
        out = _entity_lookup(graph, spec)
    elif kind == "neighbors":
        out = _neighbors(graph, spec)
    else:
        out = _unsupported(graph, spec)
    out["spec"] = _clean_spec(spec)
    out.setdefault("kind", kind)
    out.setdefault("error", None)
    if not out.get("executed") and not out.get("error"):
        out["error"] = {"code": "not_executed", "message": "query did not execute"}
    return out


def _clean_spec(spec):
    """Keep only JSON-safe scalars so the stored spec is portable."""
    safe = (str, int, float, bool, type(None))
    clean = {}
    for key, value in (spec or {}).items():
        if isinstance(value, safe):
            clean[key] = value
        elif isinstance(value, list) and all(isinstance(v, safe) for v in value):
            clean[key] = list(value)
    return clean


def default_queries(graph):
    return [
        {"id": "Q1", "kind": "shared_methods", "question": "两篇论文共享哪些方法，各自证据在哪？",
         "question_en": "Which methods are shared by both papers, and where is each evidenced?"},
        {"id": "Q2", "kind": "material_identity", "question": "两篇论文中的材料是否同一对象，能否合并？",
         "question_en": "Do the two papers study the same material object, and may the nodes be merged?"},
        {"id": "Q3", "kind": "comparable_claims", "question": "跨篇结论是否可比，哪些存在冲突或不可比？",
         "question_en": "Are the cross-paper claims comparable, and where do they conflict?"},
    ]


def _visible(graph, spec):
    """Default answers use direct evidence only; supported edges need opting in."""
    if spec.get("include_supported"):
        return graph["edges"]
    return [e for e in graph["edges"] if e.get("evidence_strength") != "supported"]


def _policy(graph, spec):
    hidden = sum(1 for e in graph["edges"] if e.get("evidence_strength") == "supported")
    return {
        "default": "direct_only",
        "include_supported": bool(spec.get("include_supported")),
        "supported_edges_in_graph": hidden,
        "note": "supported edges stay in the graph and in exports; they are excluded from default answers",
    }


def _shared_methods(graph, spec):
    methods = [n for n in graph["nodes"] if n["type"] == "Method"]
    edges = _visible(graph, spec)
    shared = [n for n in methods if len(n["source_ids"]) >= 2]
    result = []
    unresolved = []
    for node in sorted(shared, key=lambda n: n["canonical"]):
        evidence = []
        for src in node["source_ids"]:
            edge = _first_edge(edges, node["id"], src, ("uses", "has_metric"))
            if edge:
                evidence.append({
                    "source_id": src,
                    "paragraph_id": edge["paragraph_id"],
                    "quote": edge["quote"],
                    "via": "edge:%s" % edge["id"],
                })
                continue
            own = _quote_for(node, src)
            if own:
                evidence.append({
                    "source_id": src,
                    "paragraph_id": _pid_for(node, src),
                    "quote": own,
                    "via": "node_mention",
                })
            else:
                evidence.append({"source_id": src, "missing": True})
                unresolved.append({"method": node["canonical"], "source_id": src,
                                   "reason": "no evidence for this paper"})
        result.append({
            "method": node["canonical"],
            "node_id": node["id"],
            "surface_forms": node["surface_forms"],
            "papers": node["source_ids"],
            "evidence": evidence,
            "merge_basis": _basis_for(graph, node["id"]),
        })
    names = [row["method"] for row in result[:6]]
    answer = ("两篇共享 %d 个方法：%s%s。每个方法都给出两篇各自的段落级证据。"
              % (len(result), "、".join(names), " 等" if len(result) > 6 else "")
              if result else "两篇没有共享的方法。")
    return {
        "query_id": spec.get("id", "Q1"),
        "kind": "shared_methods",
        "question": spec.get("question"),
        "question_en": spec.get("question_en"),
        "executed": True,
        "result": {
            "answer": answer,
            "n_shared_methods": len(result),
            "shared_methods": result,
            "n_methods_total": len(methods),
            "evidence_policy": _policy(graph, spec),
        },
        "evidence": [e for row in result for e in row["evidence"]],
        "undetermined": unresolved,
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
                if (edge["type"] == "instance_of" and edge["subject_id"] == smp["id"]
                        and edge["object_id"] == node["id"]):
                    instances.setdefault(smp["source_ids"][0], []).append(smp["canonical"])
        evidence = [e for e in (_first_source(node, sid) for sid in node["source_ids"]) if e]
        rows.append({
            "material_class": node["canonical"],
            "node_id": node["id"],
            "papers": node["source_ids"],
            "n_mentions": node.get("n_mentions", 0),
            "same_physical_object": False,
            "decision": "merge_class_only",
            "reason": "same material class, but each paper reports its own samples/conditions; values are not pooled",
            "per_paper_instances": instances,
            "evidence": evidence,
        })
    do_not_merge = [
        row for row in graph.get("kept_separate", [])
        if row.get("rule") in ("INSTANCE_ISOLATION", "CLASS_VS_INSTANCE")
    ]
    if rows:
        # pick the class that actually carries per-paper samples, not the alphabetically first
        top = max(rows, key=lambda r: (len(r.get("per_paper_instances") or {}), r.get("n_mentions", 0)))
        instances = top.get("per_paper_instances") or {}
        detail = "；".join("%s 的样品 %s" % (k, "、".join(v[:3])) for k, v in instances.items()) or "未抽到具体样品名"
        answer = ("共享 %d 个材料类，其中 %s 在两篇都有出现（%s）。"
                  "材料类可以共享一个节点，但各篇的样品与数值不可合并。"
                  % (len(rows), top["material_class"], detail))
    else:
        answer = "未发现跨篇共享材料类。"
    return {
        "query_id": spec.get("id", "Q2"),
        "kind": "material_identity",
        "question": spec.get("question"),
        "question_en": spec.get("question_en"),
        "executed": True,
        "result": {
            "answer": answer,
            "n_shared_classes": len(rows),
            "shared_classes": rows,
            "do_not_merge": do_not_merge,
            "evidence_policy": _policy(graph, spec),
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


def _hidden_metrics(graph, spec):
    """Metrics whose only cross-paper evidence is a weak edge, excluded by default."""
    if spec.get("include_supported"):
        return []
    strong, weak = {}, {}
    for edge in graph["edges"]:
        if edge["type"] != "has_metric":
            continue
        target = strong if edge.get("evidence_strength") != "supported" else weak
        target.setdefault(edge["object_id"], set()).add(edge["source_id"])
    return sorted(
        node["canonical"]
        for node in graph["nodes"]
        if node["id"] in weak and node["id"] not in strong and len(weak[node["id"]]) >= 2
    )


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
        for edge in _visible(graph, spec):
            if edge["type"] != "has_metric" or edge["object_id"] != metric["id"]:
                continue
            bucket = per_paper.setdefault(edge["source_id"], [])
            bucket.append({
                "value_text": value_near(edge["quote"], metric["canonical"]),
                "condition": edge["condition"],
                "paragraph_id": edge["paragraph_id"],
                "quote": edge["quote"],
                "quote_display": truncate(edge["quote"], 220),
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

    metric_names = [row["metric"] for row in metric_rows[:5]]
    hidden = _hidden_metrics(graph, spec)
    answer = ("两篇都测到 %d 个相同指标（%s），但数值来自不同样品与测试条件，判定不可比；"
              "可共享的只是方法/指标这一层，不是数值层。"
              % (len(metric_rows), "、".join(metric_names))) if metric_rows else "未发现两篇都测量且可并置的指标。"
    if hidden and not spec.get("include_supported"):
        answer += "另有 %d 个指标（%s）只有较弱证据，默认未计入，可用 --include-supported 查看。" % (
            len(hidden), "、".join(hidden[:5]))
    return {
        "query_id": spec.get("id", "Q3"),
        "kind": "comparable_claims",
        "question": spec.get("question"),
        "question_en": spec.get("question_en"),
        "executed": True,
        "result": {
            "answer": answer,
            "claims_by_paper": {k: len(v) for k, v in by_source.items()},
            "metrics_seen_in_both": metric_rows,
            "evidence_policy": _policy(graph, spec),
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
        return _unsupported(graph, spec, reason="edge id not found", code="edge_not_found")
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
        "undetermined": [] if hits else [{"code": "node_not_found", "reason": "no node matched", "text": needle}],
        "limitations": [],
    }


def _neighbors(graph, spec):
    nid = spec.get("node_id")
    known = any(n["id"] == nid for n in graph["nodes"])
    if not known:
        return _unsupported(graph, spec, reason="node id not found", code="node_not_found")
    out = [e for e in graph["edges"] if e["subject_id"] == nid or e["object_id"] == nid]
    return {
        "query_id": spec.get("id", "Q"),
        "kind": "neighbors",
        "question": spec.get("question") or ("与 %s 相连的关系有哪些？" % nid),
        "executed": True,
        "result": {"n_edges": len(out), "edges": out},
        "evidence": [{"source_id": e["source_id"], "paragraph_id": e["paragraph_id"], "quote": e["quote"]} for e in out],
        "undetermined": [] if out else [{"code": "no_matching_relation", "reason": "isolated node", "node_id": nid}],
        "limitations": [],
    }


def _unsupported(graph, spec, reason="unsupported query kind", code="unknown_kind"):
    return {
        "query_id": spec.get("id", "Q"),
        "kind": spec.get("kind") or spec.get("query"),
        "question": spec.get("question"),
        "executed": False,
        "error": {"code": code, "message": reason},
        "result": None,
        "evidence": [],
        "undetermined": [{"reason": reason}],
        "limitations": ["supported kinds: shared_methods, material_identity, comparable_claims, evidence_for, entity, neighbors"],
    }


def _first_edge(edges, node_id, source_id, types):
    for edge in edges:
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


def _pid_for(node, source_id):
    for src in node.get("sources") or []:
        if src["source_id"] == source_id:
            return src["paragraph_id"]
    return None


def _first_source(node, source_id):
    """One evidence record from the requested paper, or None."""
    for src in node.get("sources") or []:
        if src["source_id"] == source_id:
            return {
                "source_id": source_id,
                "paragraph_id": src["paragraph_id"],
                "quote": src["quote"],
            }
    return None


def _basis_for(graph, node_id):
    for row in graph.get("merges", []):
        if row.get("node_id") == node_id:
            return row.get("basis")
    return None


