"""Read selected DOCX and EPUB XML parts in memory. No extraction to disk."""
from __future__ import annotations

import posixpath
import re
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED

from .markup import Markup
from .model import AuditError, Document, MAX_FILE, MAX_XML, MAX_ENTRIES

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
EPUB = "{http://www.idpf.org/2007/ops}"
XHTML = "{http://www.w3.org/1999/xhtml}"
IGNORED = {W + key for key in ("del", "moveFrom", "txbxContent", "pict")}


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


class Archive:
    def __init__(self, archive: ZipFile):
        self.archive = archive
        entries = archive.infolist()
        self.names = set(archive.namelist())
        self.remaining = MAX_FILE
        if len(entries) > MAX_ENTRIES or sum(e.file_size for e in entries) > MAX_FILE:
            raise AuditError("Archive exceeds the uncompressed size or entry limit.")
        if len(self.names) != len(entries):
            raise AuditError("Duplicate archive entries.")
        if any(e.flag_bits & 1 for e in entries):
            raise AuditError("Encrypted archives are unsupported.")

    def xml(self, name: str) -> ET.Element:
        if name not in self.names:
            raise AuditError("A required document part is missing.")
        info = self.archive.getinfo(name)
        if info.compress_type not in (ZIP_STORED, ZIP_DEFLATED):
            raise AuditError("Unsupported compression method.")
        if info.file_size > min(MAX_XML, self.remaining):
            raise AuditError("XML read limit exceeded.")
        self.remaining -= info.file_size
        text = self.archive.read(info).decode("utf-8-sig")
        text = re.sub(r"<!DOCTYPE\s+html\s*>", "", text, flags=re.I)
        if "\0" in text or re.search(r"<!\s*(DOCTYPE|ENTITY)\b", text, re.I):
            raise AuditError("Unsupported XML encoding or declaration.")
        try:
            return ET.fromstring(text)
        except ET.ParseError:
            raise AuditError("Malformed document XML.") from None


def internal_path(base: str, href: str) -> str:
    u = urlsplit(href)
    decoded = unquote(u.path)
    if u.scheme or u.netloc or not decoded or decoded.startswith("/") or "\\" in decoded:
        raise AuditError("Expected a local EPUB resource.")
    path = posixpath.normpath(posixpath.join(base, decoded))
    if path == ".." or path.startswith("../") or "\0" in path:
        raise AuditError("Invalid EPUB member path.")
    return path


def _heading_levels(archive):
    result = {}
    if "word/styles.xml" in archive.names:
        for style in archive.xml("word/styles.xml").iter(W + "style"):
            key = style.get(W + "styleId")
            name = style.find(W + "name")
            outline = style.find(f"./{W}pPr/{W}outlineLvl")
            if outline is not None and re.fullmatch("[0-8]", outline.get(W + "val", "")):
                result[key] = int(outline.get(W + "val")) + 1
            elif name is not None:
                m = re.fullmatch(r"heading\s*([1-9])", name.get(W + "val", ""), re.I)
                if m:
                    result[key] = int(m[1])
    return result


def _paragraph_level(p, levels):
    style = p.find(f"./{W}pPr/{W}pStyle")
    outline = p.find(f"./{W}pPr/{W}outlineLvl")
    if outline is not None:
        value = outline.get(W + "val", "")
        if re.fullmatch("[0-8]", value):
            return int(value) + 1
        if value == "9":
            return 0
    key = style.get(W + "val", "") if style is not None else ""
    match = re.fullmatch(r"Heading([1-9])", key, re.I)
    return levels.get(key, int(match[1]) if match else 0)


def _word_nodes(node):
    if node.tag in IGNORED:
        return
    yield node
    for child in node:
        yield from _word_nodes(child)


def _word_text(node):
    for n in _word_nodes(node):
        if n.tag == W + "t":
            yield n.text or ""
        elif n.tag in {W + "tab", W + "br", W + "cr", W + "p"}:
            yield " "


def read_docx(archive: Archive) -> Document:
    doc = Document.structured("docx")
    body = archive.xml("word/document.xml").find(W + "body")
    if body is None:
        raise AuditError("Expected a WordprocessingML document body.")
    levels = _heading_levels(archive)
    rels = {}
    rel_part = "word/_rels/document.xml.rels"
    if rel_part in archive.names:
        for entry in archive.xml(rel_part):
            if entry.get("TargetMode") == "External" and entry.get("Type", "").endswith("/hyperlink"):
                rels[entry.get("Id")] = entry.get("Target", "")
    notes = []
    number = 0
    for node in _word_nodes(body):
        if node.tag == W + "p":
            number += 1
            doc.add(f"paragraph {number}", "".join(_word_text(node)), _paragraph_level(node, levels))
        elif node.tag == W + "tbl":
            doc.counts["tables"] += 1
        elif node.tag == A + "blip":
            doc.counts["image_refs"] += 1
        elif node.tag == M + "oMath":
            doc.counts["equations"] += 1
            doc.warn("Word equations are counted but their contents are excluded.")
        elif node.tag == W + "hyperlink" and node.get(R + "id"):
            target = rels.get(node.get(R + "id"))
            if target:
                doc.link(target)
            else:
                doc.warn("A Word hyperlink relationship could not be resolved.")
        elif node.tag in (W + "footnoteReference", W + "endnoteReference"):
            doc.counts["note_refs"] += 1
            notes.append((local(node.tag).removesuffix("Reference"), node.get(W + "id")))
    if notes:
        bodies = {}
        for kind in ("footnote", "endnote"):
            path = f"word/{kind}s.xml"
            if path in archive.names:
                for entry in archive.xml(path).iter(W + kind):
                    bodies[kind, entry.get(W + "id")] = " ".join("".join(_word_text(entry)).split())
        for key in notes:
            if key in bodies:
                doc.notes.append(bodies[key])
            else:
                doc.warn("A referenced Word note body was unavailable.")
    for key, label in [("txbxContent", "text boxes"), ("pict", "legacy pictures"),
                       ("altChunk", "embedded documents"), ("instrText", "field instructions")]:
        if next(body.iter(W + key), None) is not None:
            doc.warn(f"DOCX contains {label} outside the supported checks.")
    doc.warn("DOCX uses main body text, excluding headers, footers and tracked deletions.")
    return doc


def _xhtml(node, reader):
    """Drive the same block builder as HTML, using XML namespaces."""
    tag = local(node.tag).lower()
    attrs = [("epub:type" if key == EPUB + "type" else key, val)
             for key, val in node.attrib.items()]
    reader.handle_starttag(tag, attrs)
    if node.text:
        reader.handle_data(node.text)
    for child in node:
        _xhtml(child, reader)
        if child.tail:
            reader.handle_data(child.tail)
    reader.handle_endtag(tag)


def read_epub(archive: Archive, ignore_title: bool) -> Document:
    if "META-INF/encryption.xml" in archive.names:
        raise AuditError("EPUBs with encryption metadata are unsupported.")
    doc = Document.structured("epub")
    roots = [n.get("full-path") for n in archive.xml("META-INF/container.xml").iter()
             if local(n.tag) == "rootfile"]
    if len(roots) != 1 or not roots[0]:
        raise AuditError("Expected a single EPUB package.")
    opf = internal_path("", roots[0])
    package = archive.xml(opf)
    manifest = next((n for n in package if local(n.tag) == "manifest"), None)
    spine = next((n for n in package if local(n.tag) == "spine"), None)
    if manifest is None or spine is None:
        raise AuditError("EPUB manifest or spine is missing.")
    items = {}
    for item in manifest:
        if local(item.tag) == "item":
            key = item.get("id")
            if not key or key in items:
                raise AuditError("Missing or duplicate EPUB item ID.")
            items[key] = item
    for i, entry in enumerate(spine, 1):
        if local(entry.tag) != "itemref":
            continue
        item = items.get(entry.get("idref"))
        if item is None:
            raise AuditError("Broken EPUB reading order reference.")
        if entry.get("linear") == "no" or "nav" in item.get("properties", "").split():
            doc.warn("Skipped EPUB navigation or non-linear content.")
            continue
        if item.get("media-type") != "application/xhtml+xml":
            raise AuditError("Only XHTML chapters are supported in EPUB.")
        path = internal_path(posixpath.dirname(opf), item.get("href", ""))
        body = archive.xml(path).find(".//" + XHTML + "body")
        if body is None:
            raise AuditError("Missing EPUB XHTML body.")
        parser = Markup(doc, f"spine {i}", ignore_title)
        _xhtml(body, parser)
        parser.finish()
    doc.warn("EPUB uses linear XHTML in reading order. CSS and layout are excluded.")
    return doc
