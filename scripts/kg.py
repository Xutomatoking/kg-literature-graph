#!/usr/bin/env python3
"""kg - literature knowledge graph skill, one command.

    python3 kg.py run --input /input --out /app/output

Stages: discover -> extract -> align -> query -> validate -> result.json.
Every stage writes its own artifact so a partial run is still inspectable, and
the process exits 0 with an honest ``status`` instead of dying on bad input.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from kgcore import contract, discovery, export, graph as graphmod, incremental, query, validate  # noqa: E402
from kgcore.util import read_json, write_json  # noqa: E402

DEFAULT_OUT = "/app/output"
DEFAULT_IN = "/input"


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(prog="kg", description="Literature knowledge graph builder")
    parser.add_argument("command", nargs="?", default="run",
                        choices=["run", "build", "query", "validate", "doctor", "selfcheck", "diff", "regress"])
    parser.add_argument("--input", default=DEFAULT_IN, help="case input directory")
    parser.add_argument("--out", default=DEFAULT_OUT, help="output directory")
    parser.add_argument("--graph", default=None, help="graph.json for query/validate")
    parser.add_argument("--case", default=None, help="sample case dir for selfcheck")
    parser.add_argument("--query-file", default=None, help="JSON list of custom queries")
    parser.add_argument("--include-supported", action="store_true",
                        help="let default answers use 'supported' (weak) edges as well")
    parser.add_argument("--prev", default=None, help="previous graph.json for incremental run")
    parser.add_argument("--before", default=None, help="previous graph.json for diff")
    parser.add_argument("--after", default=None, help="current graph.json for diff")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "doctor":
        return cmd_doctor(args)
    if args.command == "selfcheck":
        return cmd_selfcheck(args)
    if args.command == "build":
        return cmd_build(args)
    if args.command == "query":
        return cmd_query(args)
    if args.command == "validate":
        return cmd_validate(args)
    if args.command == "diff":
        return cmd_diff(args)
    if args.command == "regress":
        return cmd_regress(args)
    return cmd_run(args)


def _corpus(input_dir):
    corpus = discovery.discover(input_dir)
    case = corpus.get("case") or {}
    corpus["case_id"] = str(case.get("case_id") or case.get("id") or os.path.basename(os.path.abspath(input_dir)))
    return corpus


def cmd_run(args):
    os.makedirs(args.out, exist_ok=True)
    try:
        corpus = _corpus(args.input)
        write_json(os.path.join(args.out, "discovery_report.json"), _discovery_report(corpus))

        graph = graphmod.build(corpus, {})
        graph["case_id"] = corpus["case_id"]
        update = None
        if args.prev and os.path.isfile(args.prev):
            update = incremental.diff(read_json(args.prev), graph)
            graph["incremental"] = update
            write_json(os.path.join(args.out, "update_log.json"), update)
        queries = _run_queries(graph, args)
        provenance = validate.validate(graph, corpus)
        write_json(os.path.join(args.out, "coverage_report.json"), provenance["coverage"])
        export.export_all(graph, args.out, queries, provenance)

        result, contract_report = contract.build_result(
            corpus, graph, queries, provenance, provenance["coverage"],
            incremental_report=update)
        contract.write_result(args.out, result, contract_report)
        _write_run_log(args.out, corpus, graph, provenance)

        digest = _digest(result, graph, provenance, contract_report, args.out)
        _emit(digest, args.quiet)
        return 0
    except Exception as exc:  # noqa: BLE001
        result = {
            "case_id": os.path.basename(os.path.abspath(args.input)),
            "status": "failed",
            "error": "%s: %s" % (type(exc).__name__, exc),
            "traceback": traceback.format_exc(limit=6),
            "limitations": ["the pipeline stopped early; no graph was produced"],
        }
        try:
            write_json(os.path.join(args.out, "result.json"), result)
        except OSError:
            pass
        _emit({"ok": False, "status": "failed", "error": result["error"]}, args.quiet)
        return 0


def cmd_build(args):
    corpus = _corpus(args.input)
    os.makedirs(args.out, exist_ok=True)
    write_json(os.path.join(args.out, "discovery_report.json"), _discovery_report(corpus))
    graph = graphmod.build(corpus, {})
    graph["case_id"] = corpus["case_id"]
    export.export_all(graph, args.out)
    _emit({"ok": True, "stage": "build", "stats": graph["stats"],
           "warnings": corpus["warnings"]}, args.quiet)
    return 0


def cmd_query(args):
    graph_path = args.graph or os.path.join(args.out, "graph.json")
    graph = read_json(graph_path)
    queries = _run_queries(graph, args)
    write_json(os.path.join(args.out, "queries.json"), queries)
    _emit({"ok": True, "n_queries": len(queries),
           "executed": sum(1 for q in queries if q.get("executed"))}, args.quiet)
    return 0


def cmd_validate(args):
    graph_path = args.graph or os.path.join(args.out, "graph.json")
    graph = read_json(graph_path)
    corpus = _corpus(args.input) if os.path.isdir(args.input) else None
    if corpus:
        # the builder adds a derived "__metadata__" paragraph; recreate it here so a
        # standalone validation sees exactly the same paragraphs as the build did
        for doc in corpus.get("documents", []):
            graphmod._ensure_metadata_paragraph(doc)
    report = validate.validate(graph, corpus)
    write_json(os.path.join(args.out, "provenance_report.json"), report)
    _emit({"ok": report["ok"], "quotes": report["quotes"], "coverage": report["coverage"],
           "n_failures": report["n_failures"]}, args.quiet)
    return 0


# 固定回归集：三轮人工抽检中出现过的边，用于验证"修复后没有回退"。
# present = 应存在；absent = 不应存在（人工判定为错误）。
REGRESSION = [
    ("absent", "uses", "carbon", "thermogravimetric"),
    ("absent", "has_metric", "carbon", "capacity"),
    ("absent", "compares_with", "LiFePO4", "PF6"),
    ("absent", "outperforms", "lfp-30", "LiFePO4"),
    ("present", "supports", "Raman spectroscopy", ""),
    ("present", "uses", "LiFePO4", "ball milling"),
    ("present", "uses", "LiFePO4", "co-precipitation"),
    ("absent", "has_metric", "FePO4", "yield"),
    ("absent", "compares_with", "lfp-30", "LiFePO4"),
    ("present", "compares_with", "lfp-30", "lfp-20"),
    ("present", "supports", "X-ray diffraction", ""),
    ("absent", "instance_of", "improving cathode", ""),
    ("present", "instance_of", "lfp-0", "LiFePO4"),
    ("absent", "has_metric", "lif", "discharge capacity"),
    ("present", "has_metric", "LiFePO4", "capacity"),
    ("absent", "supports", "calcination", ""),
    ("present", "instance_of", "[bmim][pf6]-modified lifepo4", "LiFePO4"),
]


def cmd_regress(args):
    graph_path = args.graph or os.path.join(args.out, "graph.json")
    graph = read_json(graph_path)
    edges = graph.get("edges") or []

    def hit(etype, subject, obj):
        for edge in edges:
            if edge["type"] != etype:
                continue
            # exact canonical match: "carbon" must not match "si@n-doped carbon"
            if (edge.get("subject_label") or "").lower() != subject.lower():
                continue
            if obj and (edge.get("object_label") or "").lower() != obj.lower():
                continue
            return edge
        return None

    rows = []
    for expect, etype, subject, obj in REGRESSION:
        found = hit(etype, subject, obj)
        ok = (expect == "present" and found) or (expect == "absent" and not found)
        rows.append({
            "expect": expect, "type": etype, "subject": subject, "object": obj,
            "found": bool(found), "pass": bool(ok),
        })
    failed = [r for r in rows if not r["pass"]]
    report = {
        "ok": not failed,
        "checks": len(rows),
        "passed": len(rows) - len(failed),
        "failed": failed,
        "rows": rows,
    }
    write_json(os.path.join(args.out, "regression_report.json"), report)
    _emit(report, args.quiet)
    return 0


def cmd_doctor(args):
    corpus = _corpus(args.input)
    report = _discovery_report(corpus)
    _emit(report, args.quiet)
    return 0


def cmd_diff(args):
    before = read_json(args.before)
    after = read_json(args.after)
    report = incremental.diff(before, after)
    write_json(os.path.join(args.out, "update_log.json"), report)
    _emit(report, args.quiet)
    return 0


def cmd_selfcheck(args):
    case_dir = args.case or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples", "case_demo")
    if not os.path.isdir(case_dir):
        _emit({"ok": False, "error": "sample case not found: %s" % case_dir}, False)
        return 1
    import shutil

    checks = []
    base = os.path.join(os.path.abspath(args.out), "_selfcheck")
    if os.path.isdir(base):
        shutil.rmtree(base, ignore_errors=True)
    first = os.path.join(base, "a")
    second = os.path.join(base, "b")
    for out in (first, second):
        os.makedirs(out, exist_ok=True)
        corpus = _corpus(case_dir)
        graph = graphmod.build(corpus, {})
        graph["case_id"] = corpus["case_id"]
        queries = _run_queries(graph, args)
        prov = validate.validate(graph, corpus)
        export.export_all(graph, out, queries, prov)
        result, contract_report = contract.build_result(corpus, graph, queries, prov, prov["coverage"])
        contract.write_result(out, result, contract_report)
        _write_run_log(out, corpus, graph, prov)

    a = read_json(os.path.join(first, "graph.json"))
    b = read_json(os.path.join(second, "graph.json"))
    checks.append(("deterministic_graph", a == b, "two runs produced identical graph.json"))
    prov = read_json(os.path.join(first, "provenance_report.json"))
    checks.append(("quotes_verified", prov["quotes"]["verified_pct"] == 100.0,
                   "%s%% of quotes re-sliced exactly" % prov["quotes"]["verified_pct"]))
    checks.append(("three_queries", len(read_json(os.path.join(first, "queries.json"))) >= 3, ">=3 queries"))
    checks.append(("merge_recorded", len(a.get("merges") or []) > 0, "%d merges" % len(a.get("merges") or [])))
    checks.append(("collision_recorded", len(a.get("kept_separate") or []) > 0,
                   "%d kept-separate records" % len(a.get("kept_separate") or [])))
    inst_ok = all(len(n["source_ids"]) == 1 for n in a["nodes"] if n["scope"] == "instance")
    checks.append(("instance_isolation", inst_ok, "no instance node spans two papers"))
    result = read_json(os.path.join(first, "result.json"))
    checks.append(("result_written", result.get("status") in ("success", "partial"),
                   "status=%s" % result.get("status")))

    ok = all(c[1] for c in checks)
    _emit({
        "ok": ok,
        "checks": [{"name": n, "pass": bool(p), "detail": d} for n, p, d in checks],
    }, False)
    return 0 if ok else 1


def _run_queries(graph, args):
    specs = query.default_queries(graph)
    if getattr(args, "include_supported", False):
        for spec in specs:
            spec["include_supported"] = True
    if args.query_file and os.path.isfile(args.query_file):
        extra = read_json(args.query_file)
        if isinstance(extra, list):
            specs = extra + specs
    return [query.run_query(graph, spec) for spec in specs]


def _discovery_report(corpus):
    return {
        "input_dir": corpus.get("input_dir"),
        "files": corpus.get("files"),
        "case_id": corpus.get("case_id"),
        "documents": [{
            "source_id": d.get("source_id"),
            "role": d.get("role"),
            "file": d.get("file"),
            "format": d.get("format"),
            "title": d.get("title"),
            "doi": d.get("doi"),
            "authors": d.get("authors"),
            "n_paragraphs": d.get("n_paragraphs"),
            "has_explicit_pids": d.get("has_explicit_pids"),
        } for d in corpus.get("documents", [])],
        "warnings": corpus.get("warnings"),
        "contract_detected": contract.extract_contract(corpus.get("case") or {}),
    }


def _write_run_log(out_dir, corpus, graph, provenance):
    lines = []
    lines.append("kg run-all")
    lines.append("input documents: %d" % len(corpus.get("documents", [])))
    for doc in corpus.get("documents", []):
        lines.append("  - %s [%s] %s paragraphs=%s pids=%s" % (
            doc.get("source_id"), doc.get("role"), doc.get("file"),
            doc.get("n_paragraphs"), "explicit" if doc.get("has_explicit_pids") else "synthetic"))
    lines.append("nodes: %d edges: %d" % (graph["stats"]["n_nodes"], graph["stats"]["n_edges"]))
    lines.append("quotes verified: %s/%s" % (
        provenance["quotes"]["verified"], provenance["quotes"]["checked"]))
    lines.append("merges: %d kept_separate: %d" % (
        len(graph.get("merges") or []), len(graph.get("kept_separate") or [])))
    for warning in corpus.get("warnings") or []:
        lines.append("warning: %s" % warning)
    with open(os.path.join(out_dir, "run.log"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")


def _digest(result, graph, provenance, contract_report, out_dir):
    top_edges = sorted(graph["edges"], key=lambda e: -e["confidence"])[:6]
    return {
        "ok": result["status"] != "failed",
        "status": result["status"],
        "case_id": result["case_id"],
        "counts": result["summary"],
        "queries": [{"id": q["query_id"], "executed": q["executed"], "question": q["question"]}
                    for q in result["queries"]["items"]],
        "provenance": provenance["quotes"],
        "merge": {"merged": len(graph.get("merges") or []),
                  "kept_separate": len(graph.get("kept_separate") or [])},
        "coverage_gaps": {
            "node_types_missing": provenance["coverage"]["node_types_missing"],
            "edge_types_missing": provenance["coverage"]["edge_types_missing"],
        },
        "contract": {"fields": contract_report["contract_fields"],
                     "unmapped": contract_report["unmapped"]},
        "sample_edges": [{"type": e["type"], "s": e["subject_label"], "o": e["object_label"],
                          "pid": e["paragraph_id"]} for e in top_edges],
        "outputs": {"result": os.path.join(out_dir, "result.json"),
                    "graph": os.path.join(out_dir, "graph.json"),
                    "readable": os.path.join(out_dir, "graph.md"),
                    "queries": os.path.join(out_dir, "queries.json"),
                    "provenance": os.path.join(out_dir, "provenance_report.json")},
    }


def _emit(obj, quiet):
    if quiet:
        return
    print(json.dumps(obj, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
