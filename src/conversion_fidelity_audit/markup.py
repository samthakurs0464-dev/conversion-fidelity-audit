"""HTML, XHTML and a deliberately limited reader for everyday Markdown."""
from __future__ import annotations

from html import unescape
from html.parser import HTMLParser
import re

from .model import AuditError, Document

BLOCK = set("address article aside blockquote br caption dd details div dl dt figcaption "
            "figure footer form h1 h2 h3 h4 h5 h6 header hr li main ol p pre section "
            "summary table tbody td th thead tr ul".split())
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
SKIP = {"head", "script", "style", "template", "nav", "noscript", "iframe", "svg"}


class Markup(HTMLParser):
    """Emit a logical block at block boundaries. Preserve adjacent inline runs."""

    def __init__(self, doc: Document, prefix: str, ignore_title: bool):
        super().__init__(convert_charrefs=True)
        self.doc, self.prefix, self.ignore_title = doc, prefix, ignore_title
        self.number = self.heading = 0
        self.fragments: list[str] = []
        self.hidden: list[str] = []
        self.note: str | None = None
        self.note_parts: list[str] = []

    def flush(self) -> None:
        text = "".join(self.fragments).strip()
        if text:
            self.number += 1
            self.doc.add(f"{self.prefix} block {self.number}", text, self.heading)
        self.fragments.clear()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        types = set((a.get("epub:type") or "").split())
        role = a.get("role") or ""
        if self.hidden:
            if tag not in VOID:
                self.hidden.append(tag)
            return
        if "titlepage" in types and self.ignore_title:
            self.doc.warn("Skipped an explicitly marked EPUB title page.")
            if tag not in VOID:
                self.hidden.append(tag)
            return
        if tag in SKIP or "hidden" in a or tag == "math" or role == "doc-backlink":
            if tag == "math":
                self.doc.counts["equations"] += 1
                self.doc.warn("MathML expressions are counted but their contents are excluded.")
            if tag == "svg":
                self.doc.warn("Inline SVG contents are excluded.")
            if tag not in VOID:
                self.hidden.append(tag)
            return
        if tag == "a" and ("noteref" in types or role == "doc-noteref"):
            self.doc.counts["note_refs"] += 1
            self.hidden.append(tag)
            return
        if self.note is not None:
            if tag in BLOCK:
                self.note_parts.append(" ")
            return
        if types & {"footnote", "endnote"} or role in {"doc-footnote", "doc-endnote"}:
            self.flush()
            self.note = tag
            return
        if tag in BLOCK:
            self.flush()
        if re.fullmatch(r"h[1-6]", tag):
            self.heading = int(tag[-1])
        elif tag == "img":
            self.doc.counts["image_refs"] += 1
        elif tag == "table":
            self.doc.counts["tables"] += 1
        elif tag == "a":
            self.doc.link(a.get("href") or "")

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if self.note is not None:
            if tag == self.note:
                self.doc.notes.append(" ".join("".join(self.note_parts).split()))
                self.note = None
                self.note_parts.clear()
            elif tag in BLOCK:
                self.note_parts.append(" ")
            return
        if tag in BLOCK:
            self.flush()
        if re.fullmatch(r"h[1-6]", tag):
            self.heading = 0

    def handle_data(self, data):
        if not self.hidden:
            (self.note_parts if self.note else self.fragments).append(data)

    def finish(self):
        self.close()
        self.flush()
        if self.hidden or self.note:
            raise AuditError("Incomplete HTML element prevents a reliable comparison.")


def read_html(text: str) -> Document:
    doc = Document.structured("html")
    reader = Markup(doc, "HTML", False)
    reader.feed(text)
    reader.finish()
    doc.warn("HTML excludes navigation, scripts, templates and hidden attributes. CSS is not evaluated.")
    return doc


def read_markdown(text: str) -> Document:
    """Extract supported Markdown constructs without evaluating raw HTML."""
    doc = Document.structured("md")
    # A Markdown dollar sign has many meanings. Do not inventory formulas here.
    del doc.counts["equations"]
    fence = None
    lines = text.splitlines()
    in_table = False
    references = {}
    note_definition = re.compile(r"^\s{0,3}\[\^([^\]]+)\]:\s*(.*)$")
    destination = re.compile(r'^\s{0,3}\[([^^\]][^\]]*)\]:\s*<?([^\s>]+)>?')
    for line in lines:
        match = destination.match(line)
        if match:
            references[match[1].casefold()] = match[2]

    def note_ref(_):
        doc.counts["note_refs"] += 1
        return ""

    def link(match):
        image, label, url, ref = match.groups()
        if image:
            doc.counts["image_refs"] += 1
            return ""
        target = url or references.get((ref or label).casefold(), "")
        if target:
            doc.link(target.strip("<>"))
        return label

    def autolink(match):
        doc.link(match[1])
        return match[1]

    def inline(value):
        # Protect code spans from formatting and link recognition.
        chunks = re.split(r"(\x60+[^\x60\n]*\x60+)", value)
        for i, chunk in enumerate(chunks):
            if i % 2:
                chunks[i] = chunk.strip(chr(96))
                continue
            chunk = re.sub(r"\[\^[^\]]+\]", note_ref, chunk)
            chunk = re.sub(r'(!?)\[([^\]\n]*)\](?:\(([^)\s]*)(?:\s+"[^"]*")?\)|\[([^\]]*)\])', link, chunk)
            chunk = re.sub(r"<(https?://[^>\s]+|mailto:[^>\s]+)>", autolink, chunk)
            chunk = re.sub(r"(\*{1,3}|~~)(?=\S)(.+?)\1", r"\2", chunk)
            chunk = re.sub(r"(?<!\w)(_{1,3})(?=\S)(.+?)\1(?!\w)", r"\2", chunk)
            chunks[i] = unescape(re.sub(r"\\([\\*_{}\[\]()#+.!>-])", r"\1", chunk))
        return "".join(chunks)

    divider = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$")
    skip_line = -1
    for i, line in enumerate(lines):
        label = f"line {i + 1}"
        if i == skip_line:
            continue
        if fence:
            if re.fullmatch(r"\s{0,3}" + re.escape(fence[0]) + "{%d,}" % len(fence) + r"\s*", line):
                fence = None
            else:
                doc.add(label, line)
            continue
        if f := re.match(r"^ {0,3}(\x60{3,}|~{3,})", line):
            fence = f[1]
            continue
        if note := note_definition.match(line):
            doc.notes.append(note[2].strip())
            continue
        if destination.match(line):
            continue
        following = lines[i + 1] if i + 1 < len(lines) else ""
        if "|" in line and divider.fullmatch(following):
            doc.counts["tables"] += 1
            in_table = True
            skip_line = i + 1
        elif "|" not in line:
            in_table = False
        if in_table:
            for cell in re.split(r"(?<!\\)\|", line.strip().strip("|")):
                doc.add(label, inline(cell))
            continue
        level = 0
        line = re.sub(r"^ {0,3}(?:>\s?)+", "", line)
        if h := re.match(r"^ {0,3}(#{1,6})\s+(.*)", line):
            level, line = len(h[1]), re.sub(r"\s+#+\s*$", "", h[2])
        elif line.strip() and re.fullmatch(r" {0,3}(?:=+|-+)\s*", following):
            level = 1 if following.strip().startswith("=") else 2
            skip_line = i + 1
        elif re.fullmatch(r" {0,3}(?:-{3,}|_{3,}|\*{3,})\s*", line):
            continue
        else:
            line = re.sub(r"^\s*(?:[-+*]|\d+[.)])\s+", "", line)
        doc.add(label, inline(line), level)
    if fence:
        doc.warn("An unclosed Markdown fence was read as code to the end.")
    doc.warn("Markdown is a subset. Nested syntax, raw HTML, multiline notes and math may differ.")
    return doc
