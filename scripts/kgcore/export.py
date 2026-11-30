"""Export the graph in formats a human or another tool can actually open."""

from __future__ import annotations

import csv
import io
import os
import xml.etree.ElementTree as ET

from .util import md_escape, truncate, write_json, write_jsonl


def export_all(graph, out_dir, queries=None, report=None):
    os.makedirs(out_dir, exist_ok=True)
    write_json(os.path.join(out_dir, "graph.json"), graph)
    write_jsonl(os.path.join(out_dir, "nodes.jsonl"), graph["nodes"])
    write_jsonl(os.path.join(out_dir, "edges.jsonl"), graph["edges"])
    _write_csv(os.path.join(out_dir, "edges.csv"), graph["edges"])
    _write_graphml(os.path.join(out_dir, "graph.graphml"), graph)
    _write_markdown(os.path.join(out_dir, "graph.md"), graph)
    if queries is not None:
        write_json(os.path.join(out_dir, "queries.json"), queries)
    if report is not None:
        write_json(os.path.join(out_dir, "provenance_report.json"), report)
    return sorted(os.listdir(out_dir))


def _write_csv(path, edges):
    cols = ["id", "type", "subject_id", "subject_label", "object_id", "object_label",
            "source_id", "paragraph_id", "evidence_strength", "attribution", "condition",
            "polarity", "confidence", "quote"]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        writer.writeheader()
        for edge in edges:
            writer.writerow({k: edge.get(k, "") for k in cols})


def _write_graphml(path, graph):
    ns = "http://graphml.graphdrawing.org/xmlns"
    ET.register_namespace("", ns)
    root = ET.Element("{%s}graphml" % ns)
    for key_id, attr, typ in (("d_type", "type", "string"), ("d_canon", "canonical", "string"),
                              ("d_scope", "scope", "string"), ("d_src", "source_ids", "string")):
        ET.SubElement(root, "{%s}key" % ns, {"id": key_id, "for": "node", "attr.name": attr, "attr.type": typ})
    for key_id, attr in (("e_type", "type"), ("e_src", "source_id"), ("e_pid", "paragraph_id"),
                         ("e_strength", "evidence_strength"), ("e_quote", "quote")):
        ET.SubElement(root, "{%s}key" % ns, {"id": key_id, "for": "edge", "attr.name": attr, "attr.type": "string"})
    g = ET.SubElement(root, "{%s}graph" % ns, {"id": "kg", "edgedefault": "directed"})
    for node in graph["nodes"]:
        el = ET.SubElement(g, "{%s}node" % ns, {"id": node["id"]})
        for key_id, value in (("d_type", node["type"]), ("d_canon", node["canonical"]),
                              ("d_scope", node["scope"]), ("d_src", ",".join(node["source_ids"]))):
            ET.SubElement(el, "{%s}data" % ns, {"key": key_id}).text = str(value)
    for edge in graph["edges"]:
        el = ET.SubElement(g, "{%s}edge" % ns, {"id": edge["id"], "source": edge["subject_id"], "target": edge["object_id"]})
        for key_id, value in (("e_type", edge["type"]), ("e_src", edge["source_id"]),
                              ("e_pid", edge["paragraph_id"]), ("e_strength", edge["evidence_strength"]),
                              ("e_quote", edge["quote"])):
            ET.SubElement(el, "{%s}data" % ns, {"key": key_id}).text = str(value)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def _write_markdown(path, graph):
    stats = graph["stats"]
    lines = []
    lines.append("# Literature knowledge graph")
    lines.append("")
    lines.append("Case: `%s`" % (graph.get("case_id") or "n/a"))
    lines.append("")
    lines.append("## Corpus")
    lines.append("")
    lines.append("| source_id | role | title | DOI | paragraphs |")
    lines.append("|---|---|---|---|---|")
    for doc in graph["documents"]:
        lines.append("| %s | %s | %s | %s | %s |" % (
            doc["source_id"], doc.get("role") or "", md_escape(doc.get("title") or ""),
            doc.get("doi") or "", doc.get("n_paragraphs")))
    lines.append("")
    lines.append("## Graph size")
    lines.append("")
    lines.append("- nodes: **%d**  edges: **%d**" % (stats["n_nodes"], stats["n_edges"]))
    lines.append("- nodes by type: " + ", ".join("%s=%d" % kv for kv in stats["nodes_by_type"].items()))
    lines.append("- edges by type: " + ", ".join("%s=%d" % kv for kv in stats["edges_by_type"].items()))
    lines.append("- edges by evidence strength: " + ", ".join("%s=%d" % kv for kv in stats["edges_by_strength"].items()))
    lines.append("")
    degree = {}
    for edge in graph["edges"]:
        degree[edge["subject_id"]] = degree.get(edge["subject_id"], 0) + 1
        degree[edge["object_id"]] = degree.get(edge["object_id"], 0) + 1
    by_id = {node["id"]: node for node in graph["nodes"]}
    top = sorted(degree.items(), key=lambda kv: (-kv[1], kv[0]))[:6]
    if top:
        lines.append("## Most connected nodes")
        lines.append("")
        lines.append("| node | type | degree | papers |")
        lines.append("|---|---|---|---|")
        for node_id, deg in top:
            node = by_id.get(node_id, {})
            lines.append("| %s | %s | %d | %s |" % (
                md_escape(truncate(node.get("canonical", node_id), 60)),
                node.get("type", ""), deg, ", ".join(node.get("source_ids") or [])))
        lines.append("")
    lines.append("## Edges (first 40)")
    lines.append("")
    lines.append("| type | subject | object | evidence | source | paragraph |")

    lines.append("|---|---|---|---|---|---|")
    for edge in graph["edges"][:40]:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            edge["type"], md_escape(truncate(edge["subject_label"], 40)),
            md_escape(truncate(edge["object_label"], 40)), edge["evidence_strength"],
            edge["source_id"], edge["paragraph_id"]))
    if len(graph["edges"]) > 40:
        lines.append("")
        lines.append("_%d further edges are in edges.csv / graph.json._" % (len(graph["edges"]) - 40))
    lines.append("")
    lines.append("## Merge decisions")
    lines.append("")
    if graph["merges"]:
        lines.append("| node | type | basis | sources |")
        lines.append("|---|---|---|---|")
        for row in graph["merges"]:
            lines.append("| %s | %s | %s | %s |" % (
                row["node_id"], row["type"], row["basis"], ", ".join(row["source_ids"])))
    else:
        lines.append("_No cross-source merge was made._")
    lines.append("")
    lines.append("## Deliberately NOT merged")
    lines.append("")
    if graph["kept_separate"]:
        lines.append("| rule | surface | reason |")
        lines.append("|---|---|---|")
        for row in graph["kept_separate"]:
            lines.append("| %s | %s | %s |" % (
                row.get("rule", ""), md_escape(str(row.get("surface", ""))), md_escape(row.get("reason", ""))))
    else:
        lines.append("_No collision was detected._")
    lines.append("")
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
