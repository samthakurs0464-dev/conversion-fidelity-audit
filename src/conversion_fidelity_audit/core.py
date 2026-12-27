"""Document comparison with bounded, location-aware evidence."""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from .model import AuditError, Document, MAX_TOKENS, tokenize
from .readers import inspect

MAX_FINDINGS = 200
WINDOW = 8


def _stream(document, options):
    tokens, starts, locations = [], [], []
    for label, text in document.blocks:
        offset = len(tokens)
        for word in tokenize(text, **options):
            if len(tokens) >= MAX_TOKENS:
                raise AuditError("Document exceeds 300,000 text tokens.")
            tokens.append(word)
        if offset < len(tokens):
            starts.append(offset)
            locations.append(label)
    if not tokens:
        raise AuditError("No supported body text remains in one or both documents.")
    return tokens, starts, locations


def _anchors(a, b):
    """Choose ordered matching windows for large inputs before refining small gaps.

    Sample disjoint windows in A, keep those unique in B and find an increasing
    subsequence by their B position. Never infer equality from a hash alone.
    """
    if min(len(a), len(b)) < WINDOW or len(a) * len(b) <= 500_000:
        return
    windows = {}
    for i in range(0, len(a) - WINDOW + 1, WINDOW):
        key = tuple(a[i:i + WINDOW])
        windows[key] = i if key not in windows else -1
    candidates, positions, tails, chain = [], {}, [], []
    for j in range(len(b) - WINDOW + 1):
        i = windows.get(tuple(b[j:j + WINDOW]), -1)
        if i >= 0:
            positions[i] = j if i not in positions else -1
    for i, j in sorted(positions.items()):
        if j < 0:
            continue
        k = bisect_left(tails, j)
        candidates.append((i, j, chain[k - 1] if k else -1))
        if k == len(tails):
            tails.append(j)
            chain.append(len(candidates) - 1)
        else:
            tails[k], chain[k] = j, len(candidates) - 1
    index = chain[-1] if chain else -1
    selected = []
    while index >= 0:
        i, j, index = candidates[index]
        selected.append((i, j))
    end = 0
    for i, j in reversed(selected):
        if j >= end:
            yield i, j
            end = j + WINDOW


def _raw_edits(a, b):
    """Only refine small uncertain regions. A coarse change still triggers review."""
    if a == b:
        return
    i = j = 0
    budget = 4_000_000
    for x, y in [*_anchors(a, b), (len(a), len(b))]:
        p, q = x, y
        while i < p and j < q and a[i] == b[j]:
            i, j = i + 1, j + 1
        while i < p and j < q and a[p - 1] == b[q - 1]:
            p, q = p - 1, q - 1
        if i != p or j != q:
            cost = (p - i) * (q - j)
            if i == p or j == q:
                yield i, p, j, q, False
            elif cost <= min(500_000, budget):
                budget -= cost
                matcher = SequenceMatcher(None, a[i:p], b[j:q], autojunk=False)
                for tag, a0, a1, b0, b1 in matcher.get_opcodes():
                    if tag != "equal":
                        yield i + a0, i + a1, j + b0, j + b1, False
            else:
                yield i, p, j, q, True
        i, j = x + WINDOW, y + WINDOW


_STOPS = frozenset(".!?。！？।")


def _align(a, b, region, lows, highs, blocks):
    """Slide a gap over equal context only, preferring complete blocks or sentences."""
    i, p, j, q, coarse = region
    if i != p and j != q:
        return region
    data, start, stop, breaks = (a, i, p, blocks[0]) if i < p else (b, j, q, blocks[1])

    def rank(offset):
        left, right = start + offset, stop + offset
        left_edge = left == 0 or left in breaks
        right_edge = right == len(data) or right in breaks
        if left_edge and right_edge:
            return 2
        return int((left_edge or data[left - 1] in _STOPS)
                   and (right_edge or data[right - 1] in _STOPS))

    best, score = 0, rank(0)
    if score < 2:
        # A shift must preserve the identical tokens outside this edit and must
        # never consume another edit. Bound the search even in repetitive books.
        for direction in (-1, 1):
            for distance in range(1, 257):
                d = distance * direction
                if direction < 0:
                    if i+d < lows[0] or j+d < lows[1] or a[p+d] != b[q+d]:
                        break
                elif p+d > highs[0] or q+d > highs[1] or a[i+d-1] != b[j+d-1]:
                    break
                candidate = rank(d)
                if candidate > score or (candidate == score and distance < abs(best)):
                    best, score = d, candidate
                if candidate == 2:
                    break
    return i + best, p + best, j + best, q + best, coarse


def _edits(a, b, a_starts=(), b_starts=()):
    pending = iter(_raw_edits(a, b))
    current = next(pending, None)
    blocks = set(a_starts), set(b_starts)
    lows = (0, 0)
    while current is not None:
        following = next(pending, None)
        highs = (following[0], following[2]) if following else (len(a), len(b))
        aligned = _align(a, b, current, lows, highs, blocks)
        yield aligned
        lows = aligned[1], aligned[3]
        current = following


def _evidence(stream, start: int, stop: int, show_text: bool) -> dict:
    tokens, offsets, labels = stream
    result = {"start": start, "end": stop}
    if start < stop:
        result["first"] = labels[bisect_right(offsets, start) - 1]
        result["last"] = labels[bisect_right(offsets, stop - 1) - 1]
    if show_text:
        result["excerpt"] = tokens[start:min(start + 48, stop)]
        result["before"] = tokens[max(0, start - 8):start]
        result["after"] = tokens[stop:stop + 8]
    return result


def _objects(doc, options):
    """Canonical supported structural inventories. Notes are compared separately."""
    def normalized(text):
        return tuple(tokenize(text, **options))
    return {
        "headings": [(level, normalized(value)) for level, value in doc.headings],
        "external_links": doc.links,
        "note_bodies": [normalized(note) for note in doc.notes],
    }


def compare(source: Document, output: Document, *, show_text: bool = False,
            ignore_case: bool = False, ignore_punctuation: bool = False) -> dict:
    """Compare two extracted documents. Offsets are zero-based and half open."""
    options = dict(ignore_case=ignore_case, ignore_punctuation=ignore_punctuation)
    left, right = _stream(source, options), _stream(output, options)
    a, b = left[0], right[0]
    source_bag, output_bag = Counter(a), Counter(b)
    missing, added = source_bag - output_bag, output_bag - source_bag
    changes = []
    total = 0
    for i, p, j, q, coarse in _edits(a, b, left[1], right[1]):
        total += 1
        if total <= MAX_FINDINGS:
            changes.append({
                "kind": "added" if i == p else "removed" if j == q else "changed",
                "coarse": coarse,
                "source": _evidence(left, i, p, show_text),
                "output": _evidence(right, j, q, show_text),
            })
    common = sorted(source.counts.keys() & output.counts.keys())
    differences = [{"feature": key, "source": source.counts[key], "output": output.counts[key]}
                   for key in common if source.counts[key] != output.counts[key]]
    inventory = []
    if common:
        original, converted = _objects(source, options), _objects(output, options)
        for key in sorted(original):
            v1, v2 = original[key], converted[key]
            if v1 == v2:
                continue
            first = next((i for i, pair in enumerate(zip(v1, v2))
                          if pair[0] != pair[1]), min(len(v1), len(v2)))
            item = {
                "feature": key, "first_different_item": first + 1,
                "source_count": len(v1), "output_count": len(v2),
            }
            if show_text:
                for name, values in [("source", v1), ("output", v2)]:
                    value = values[first] if first < len(values) else None
                    if value is None:
                        item[name] = None
                    elif key == "headings":
                        item[name] = {"level": value[0], "text": " ".join(value[1][:48])[:500]}
                    elif key == "note_bodies":
                        item[name] = " ".join(value[:48])[:500]
                    else:
                        item[name] = value[:500]
            inventory.append(item)

    absent = sum(missing.values())
    result = {
        "schema_version": 2,
        "source_format": source.kind, "output_format": output.kind,
        "source_tokens": len(a), "output_tokens": len(b),
        "missing_token_occurrences": absent,
        "added_token_occurrences": sum(added.values()),
        "source_token_retention_percent": round(100 * (len(a) - absent) / len(a), 4),
        "exact_normalized_token_sequence_match": a == b,
        "options": {**options, "show_text": show_text},
        "review_needed": bool(a != b or differences or inventory),
        "text_change_count": total, "changes": changes, "truncated": total > len(changes),
        "compared_features": common, "structural_count_differences": differences,
        "inventory_differences": inventory,
        "limitations": list(dict.fromkeys(source.warnings + output.warnings)) + [
            "Retention counts shared token occurrences regardless of order. Check edits and structure even at 100%.",
            "Image and formula counts cannot establish that their contents match. Layout is not compared.",
        ],
    }
    if show_text:
        result.update(missing_token_examples=missing.most_common(20),
                      added_token_examples=added.most_common(20))
    return result


def audit(source: str | Path, output: str | Path, *, show_text: bool = False,
          ignore_case: bool = False, ignore_punctuation: bool = False,
          ignore_title_page: bool = False) -> dict:
    """Compare a source file with an export. Omit document text by default."""
    result = compare(inspect(source, ignore_title_page=ignore_title_page),
                     inspect(output, ignore_title_page=ignore_title_page),
                     show_text=show_text, ignore_case=ignore_case,
                     ignore_punctuation=ignore_punctuation)
    result["options"]["ignore_title_page"] = ignore_title_page
    return result
