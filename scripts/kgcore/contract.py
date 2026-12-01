"""Assemble ``result.json`` that honours the case's own output contract.

The contract is supplied per case and may be a list of field names, a mapping of
field -> description, or nested under ``output_contract`` / ``required_fields``.
We never guess silently: fields we cannot map are listed in
``contract_report.json`` so the gap is visible instead of fabricated.
"""

from __future__ import annotations

from .util import write_json

SYNONYMS = [
    ("case_id", ("case_id", "caseid", "id", "sample_id", "task_id")),
    ("status", ("status", "state", "run_status")),
    ("queries", ("quer", "question", "qa")),
    ("graph", ("graph", "kg", "nodes", "edges", "triple")),
    ("evidence", ("evidence", "citation", "source", "provenance", "trace", "locat")),
    ("merge", ("merge", "align", "alias", "dedup", "identity")),
    ("uncertainty", ("uncertain", "ambigu", "unknown", "unreported", "conflict")),
    ("limitations", ("limit", "caveat", "boundary")),
    ("summary", ("summary", "answer", "conclusion", "result", "finding", "main")),
    ("artifacts", ("artifact", "file", "path", "output")),
]


def extract_contract(case: dict):
    if not isinstance(case, dict):
        return []
    raw = case.get("output_contract") or case.get("outputContract")
    if raw is None:
        for key in ("required_fields", "required_outputs", "outputs", "contract"):
            if key in case:
                raw = case[key]
                break
    if isinstance(raw, dict):
        return list(raw.keys())
    if isinstance(raw, list):
        out = []
        for item in raw:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key")
                if name:
                    out.append(str(name))
        return out
    if isinstance(raw, str):
        return [raw]
    return []


def build_result(corpus, graph, queries, provenance, coverage, status=None, incremental_report=None):
    docs = graph.get("documents") or []
    stats = graph.get("stats") or {}
    executed = [q for q in queries if q.get("executed")]
    failed_queries = [q for q in queries if not q.get("executed")]

    status = status or _decide_status(docs, graph, provenance, executed)
    uncertainty = []
    for q in queries:
        for item in q.get("undetermined") or []:
            uncertainty.append({"query_id": q.get("query_id"), "item": item})
    for row in graph.get("kept_separate") or []:
        uncertainty.append({"kind": "not_merged", "surface": row.get("surface") or row.get("node_ids"),
                            "reason": row.get("reason")})
    for warning in corpus.get("warnings") or []:
        uncertainty.append({"kind": "input_warning", "detail": warning})

    limitations = [
        "evidence is bound to the organizers' paragraph ids; PDF page numbers are not available and are not invented",
        "figures/tables are captured only through their captions; pixel-level data and supplementary files are out of scope",
        "relation recall is bounded by the cue lexicon; relations without an in-sentence cue stay unasserted",
    ]
    if graph["stats"]["edges_by_strength"].get("candidate"):
        limitations.append("candidate edges are reported separately and never counted as asserted facts")
    if any(not d.get("has_explicit_pids") for d in docs):
        limitations.append("at least one source lacked paragraph ids; deterministic ids (p1..pN) were assigned")

    unreported = _unreported(graph, coverage, docs)

    result = {
        "case_id": corpus.get("case_id") or (corpus.get("case") or {}).get("case_id") or "",
        "status": status,
        "task": "literature_knowledge_graph",
        "summary": {
            "n_documents": len(docs),
            "n_nodes": stats.get("n_nodes", 0),
            "n_edges": stats.get("n_edges", 0),
            "n_queries_executed": len(executed),
            "nodes_by_type": stats.get("nodes_by_type", {}),
            "edges_by_type": stats.get("edges_by_type", {}),
            "answer": _headline(graph),
        },
        "graph": {
            "path": "graph.json",
            "nodes": "nodes.jsonl",
            "edges": "edges.jsonl",
            "edge_table": "edges.csv",
            "graphml": "graph.graphml",
            "readable": "graph.md",
            "n_nodes": stats.get("n_nodes", 0),
            "n_edges": stats.get("n_edges", 0),
        },
        "queries": {
            "path": "queries.json",
            "executed": len(executed),
            "failed": len(failed_queries),
            "items": [_query_brief(q) for q in queries],
        },
        "evidence": {
            "report": "provenance_report.json",
            "checked": (provenance or {}).get("quotes", {}).get("checked", 0),
            "verified": (provenance or {}).get("quotes", {}).get("verified", 0),
            "verified_pct": (provenance or {}).get("quotes", {}).get("verified_pct", 0.0),
            "locator_kind": "jats_paragraph_id",
        },
        "merge_decisions": {
            "merged": len(graph.get("merges") or []),
            "kept_separate": len(graph.get("kept_separate") or []),
            "ledger": "graph.json#merges",
        },
        "coverage": coverage,
        "domain": graph.get("domain") or {},
        "unreported": unreported,
        "uncertainty": uncertainty[:40],
        "limitations": limitations,
        "change_log": _change_log(graph, incremental_report),
        "artifacts": {
            "discovery_report": "discovery_report.json",
            "coverage_report": "coverage_report.json",
            "result": "result.json",
        },
    }

    contract_fields = extract_contract(corpus.get("case") or {})
    contract_report = {"contract_fields": contract_fields, "mapped": {}, "unmapped": []}
    for field in contract_fields:
        value = _value_for(field, result)
        if value is None:
            contract_report["unmapped"].append(field)
        else:
            contract_report["mapped"][field] = value
            result.setdefault("contract", {})[field] = value
    contract_report["ok"] = not contract_report["unmapped"]
    return result, contract_report


def write_result(out_dir, result, contract_report):
    write_json("%s/result.json" % out_dir.rstrip("/\\"), result)
    write_json("%s/contract_report.json" % out_dir.rstrip("/\\"), contract_report)


def _decide_status(docs, graph, provenance, executed):
    if not docs:
        return "failed"
    if not graph.get("nodes"):
        return "failed"
    quotes = (provenance or {}).get("quotes", {})
    if provenance and not provenance.get("ok"):
        return "partial"
    if quotes.get("verified_pct", 0) < 100:
        return "partial"
    if len(executed) < 3:
        return "partial"
    return "success"


def _headline(graph):
    stats = graph.get("stats", {})
    merges = len(graph.get("merges") or [])
    kept = len(graph.get("kept_separate") or [])
    return (
        "%d papers -> %d nodes / %d edges; %d concept merges with recorded basis, "
        "%d identity collisions deliberately kept apart; every node and edge carries a "
        "paragraph-level quote." % (
            stats.get("n_documents", 0), stats.get("n_nodes", 0), stats.get("n_edges", 0), merges, kept)
    )


def _query_brief(q):
    return {
        "query_id": q.get("query_id"),
        "kind": q.get("kind"),
        "question": q.get("question"),
        "executed": q.get("executed"),
        "n_evidence": len(q.get("evidence") or []),
        "n_undetermined": len(q.get("undetermined") or []),
    }


def _change_log(graph, incremental_report=None):
    if incremental_report:
        return {
            "mode": "incremental",
            "summary": incremental_report.get("summary"),
            "policy": incremental_report.get("policy"),
            "ok": incremental_report.get("ok"),
        }
    return {
        "mode": "full_build",
        "stable_ids": "node ids are content-addressed; adding a paper does not renumber existing nodes",
        "renumbering": "none",
        "added_documents": [d.get("source_id") for d in graph.get("documents", [])],
    }


def _unreported(graph, coverage, docs):
    """Things the material does not say — stated as gaps, never filled in."""
    items = []
    for row in graph.get("comparisons") or []:
        if row.get("verdict") == "comparable":
            continue
        items.append("%s：两篇的数值不可直接比较（%s）" % (row.get("metric"), row.get("reason")))
    edge_types = {edge["type"] for edge in graph.get("edges") or []}
    if "contradicts" not in edge_types:
        items.append("未发现跨篇明确的矛盾陈述；这不代表两篇结论一致，只表示没有可直接引用的对立证据")
    for missing in coverage.get("edge_types_missing") or []:
        items.append("材料中未出现 %s 关系的直接证据（无同句线索）" % missing)
    for doc in docs:
        sid = doc.get("source_id")
        present = {node["type"] for node in graph.get("nodes") or [] if sid in node.get("source_ids", [])}
        for wanted in ("Material", "Method", "Metric", "Claim"):
            if wanted not in present:
                items.append("论文 %s 未抽到 %s 类实体：可能确实未报告，也可能未被规则覆盖" % (sid, wanted))
    return items


def _value_for(field, result):
    low = field.lower()
    for key, needles in SYNONYMS:
        if any(n in low for n in needles):
            return result.get(key) if key != "merge" else result.get("merge_decisions")
    return None
