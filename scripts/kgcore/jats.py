"""JATS XML -> Document.

The evaluation material is publisher JATS, where a paragraph's identity is the
organizer's ``@id`` on ``<p>``/``<sec>``. That id is the only legitimate
"location" in this task; PDF page numbers do not exist here and must never be
invented. When a document has no ids we synthesise deterministic ones
(``p1``, ``p2``) and record that we did so in ``pid_source``.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from .util import norm_space, short_hash

NS = re.compile(r"\s+xmlns=\"[^\"]*\"")  # strip the default namespace only; keep xmlns:xlink etc.

# Elements whose text is bibliographic noise or non-paragraph machinery.
SKIP_TEXT = {
    "xref", "fn", "table", "graphic", "inline-graphic", "object-id",
    "supplementary-material", "author-notes", "ack", "back", "ref-list",
}

CAPTION_SKIP = {"table", "graphic", "inline-graphic", "xref"}


def ln(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text_of(el, skip):
    parts = []

    def rec(node):
        if ln(node.tag) in skip:
            if node.tail:
                parts.append(node.tail)
            return
        if node.text:
            parts.append(node.text)
        for child in node:
            rec(child)
        if node.tail:
            parts.append(node.tail)

    rec(el)
    return norm_space("".join(parts))


class Document(dict):
    """Plain dict with attribute access is overkill here; keep it a dict."""

    pass


def parse(xml_text: str, source_id: str, filename: str) -> dict:
    xml_text = NS.sub("", xml_text)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        # Some feeds wrap the article; retry from the first <article>.
        idx = xml_text.find("<article")
        if idx < 0:
            raise
        root = ET.fromstring(xml_text[idx:])

    paragraphs = []
    counter = {"n": 0}
    sections = []

    def add_paragraph(pid, section, text, kind="body"):
        text = norm_space(text)
        if len(text) < 40:
            return
        counter["n"] += 1
        paragraphs.append({
            "paragraph_id": pid,
            "section": section,
            "order": counter["n"],
            "text": text,
            "kind": kind,
            "pid_source": "jats" if pid and not pid.startswith("p") else "synthetic",
        })

    def walk(el, section):
        for child in el:
            tag = ln(child.tag)
            if tag == "sec":
                label = _text_of_child(child, "label")
                title = _text_of_child(child, "title")
                name = norm_space(" ".join(x for x in (label, title) if x)) or "section"
                walk(child, section + [name])
            elif tag == "p":
                pid = child.get("id")
                if not pid:
                    pid = "p%d" % (counter["n"] + 1)
                add_paragraph(pid, " / ".join(section), _text_of(child, SKIP_TEXT))
            elif tag in ("fig", "table-wrap"):
                pid = child.get("id") or ("fig%d" % (counter["n"] + 1))
                label = _text_of_child(child, "label")
                caption = ""
                for sub in child:
                    if ln(sub.tag) == "caption":
                        caption = _text_of(sub, CAPTION_SKIP)
                text = norm_space(" ".join(x for x in (label, caption) if x))
                add_paragraph(pid, " / ".join(section), text, kind="figure" if tag == "fig" else "table")

    body = _find(root, "body")
    if body is not None:
        walk(body, [])

    meta = extract_meta(root, source_id)
    meta.update({
        "source_id": source_id,
        "file": filename,
        "format": "jats",
        "paragraphs": paragraphs,
        "n_paragraphs": len(paragraphs),
        "has_explicit_pids": any(p["pid_source"] == "jats" for p in paragraphs),
    })
    return meta


def _text_of_child(el, name):
    for sub in el:
        if ln(sub.tag) == name:
            return _text_of(sub, {"xref"})
    return ""


def _find(root, name):
    for el in root.iter():
        if ln(el.tag) == name:
            return el
    return None


def extract_meta(root, fallback_id: str) -> dict:
    doi = None
    for el in root.iter():
        if ln(el.tag) == "article-id" and (el.get("pub-id-type") or "").lower() == "doi":
            doi = (el.text or "").strip()
            break

    title = ""
    for el in root.iter():
        if ln(el.tag) == "article-title":
            title = _text_of(el, {"xref"})
            break

    authors = []
    for el in root.iter():
        if ln(el.tag) == "contrib" and (el.get("contrib-type") or "author") == "author":
            surname = given = ""
            for sub in el.iter():
                if ln(sub.tag) == "surname":
                    surname = (sub.text or "").strip()
                elif ln(sub.tag) == "given-names":
                    given = (sub.text or "").strip()
            name = norm_space((given + " " + surname).strip())
            if name and name not in authors:
                authors.append(name)

    year = None
    for el in root.iter():
        if ln(el.tag) == "pub-date":
            for sub in el:
                if ln(sub.tag) == "year" and (sub.text or "").strip().isdigit():
                    year = int(sub.text.strip())
                    break
            if year:
                break

    license_text = ""
    for el in root.iter():
        if ln(el.tag) == "license":
            license_text = _text_of(el, {"xref"})
            break

    journal = ""
    for el in root.iter():
        if ln(el.tag) == "journal-title":
            journal = _text_of(el, {"xref"})
            break

    return {
        "title": title,
        "doi": doi,
        "authors": authors,
        "year": year,
        "license": license_text,
        "journal": journal,
    }
