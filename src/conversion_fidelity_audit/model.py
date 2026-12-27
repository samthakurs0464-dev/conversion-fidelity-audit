"""The common representation shared by the readers and comparator."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata

MAX_FILE = 100 * 1024 * 1024
MAX_XML = 12 * 1024 * 1024
MAX_BLOCKS = 100_000
MAX_TOKENS = 300_000
MAX_TEXT = 8_000_000
MAX_ENTRIES = 10_000
FEATURES = ("headings", "image_refs", "external_links", "note_refs", "tables", "equations")


class AuditError(Exception):
    """Unable to complete this audit. No pass/fail inference is possible."""


@dataclass
class Document:
    """A block has a generated location label and the text the reader found."""

    kind: str
    blocks: list[tuple[str, str]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    headings: list[tuple[int, str]] = field(default_factory=list)
    links: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    _size: int = field(default=0, init=False, repr=False)

    @classmethod
    def structured(cls, kind: str) -> Document:
        return cls(kind, counts=dict.fromkeys(FEATURES, 0))

    def add(self, location: str, text: str, heading: int = 0) -> None:
        text = text.strip()
        if not text:
            return
        self._size += len(text)
        if self._size > MAX_TEXT or len(self.blocks) >= MAX_BLOCKS:
            raise AuditError("Extracted text exceeds the block or character limit.")
        self.blocks.append((location, text))
        if heading:
            self.counts["headings"] += 1
            self.headings.append((heading, text))

    def link(self, target: str) -> None:
        if re.match(r"^(?:https?://|mailto:|//)", target.strip(), re.I):
            self.counts["external_links"] += 1
            self.links.append(target.strip())

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)


def tokenize(text: str, *, ignore_case: bool = False,
             ignore_punctuation: bool = False):
    """Split words, combining marks, individual Han characters and punctuation."""
    text = unicodedata.normalize("NFC", text)
    if ignore_case:
        text = text.casefold()
    word: list[str] = []
    for ch in text:
        category = unicodedata.category(ch)
        han = ("\u3400" <= ch <= "\u9fff" or "\U00020000" <= ch <= "\U000323af")
        if (category[0] in "LMN" or ch == "_") and not han:
            word.append(ch)
            continue
        if word:
            yield "".join(word)
            word.clear()
        if not ch.isspace() and not (ignore_punctuation and category[0] == "P"):
            yield ch
    if word:
        yield "".join(word)
