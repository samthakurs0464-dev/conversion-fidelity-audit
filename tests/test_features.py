"""Public API behavior, genuine converter fixtures, and comparison invariants."""
import io
import json
import random
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from conversion_fidelity_audit import audit, inspect, AuditError
from conversion_fidelity_audit.cli import main
from conversion_fidelity_audit.core import _edits
from conversion_fidelity_audit.model import tokenize
from conversion_fidelity_audit.office import W, R, M, A

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "pandoc"


class Comparisons(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = Path(t.name)

    def write(self, name, content):
        p = self.path / name
        p.write_text(content, encoding="utf-8")
        return p

    def command(self, *args):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(map(str, args)))
        return code, out.getvalue(), err.getvalue()

    def test_sample_sentence_boundaries_and_destinations(self):
        result = audit(ROOT / "examples/coast.md", ROOT / "examples/coast.html", show_text=True)
        edit, removed, added = result["changes"]
        self.assertEqual((edit["source"]["excerpt"], edit["output"]["excerpt"]), (["48"], ["24"]))
        self.assertEqual(removed["source"]["first"], "line 5")
        self.assertEqual(removed["source"]["excerpt"][-2:], ["tide", "."])
        self.assertEqual(added["output"]["excerpt"], ["Appendix", "available", "on", "request", "."])
        self.assertEqual({i["feature"] for i in result["inventory_differences"]},
                         {"headings", "external_links"})
        self.assertEqual(result["missing_token_occurrences"], 10)
        self.assertEqual(result["added_token_occurrences"], 5)

    def test_shared_opening_does_not_split_a_missing_line(self):
        for suffix in ("", ".", "।"):
            lines = [f"The recorder found {i} birds near the shore{suffix}" for i in range(4)]
            original = self.write("original.txt", "\n".join(lines))
            export = self.write("export.txt", "\n".join(lines[:1] + lines[2:]))
            for a, b, side in ((original, export, "source"), (export, original, "output")):
                change, = audit(a, b, show_text=True)["changes"]
                self.assertEqual(change[side]["first"], "line 2")
                self.assertEqual(change[side]["last"], "line 2")
                self.assertEqual(change[side]["excerpt"], list(tokenize(lines[1])))

    def test_equal_span_invariant_with_punctuation_and_block_edges(self):
        rng = random.Random(32323)
        for _ in range(150):
            a, b = [[rng.choice(("a", "b", ".", "?", "。")) for _ in range(rng.randrange(1, 50))]
                    for _ in range(2)]
            x = y = 0
            for i, p, j, q, _ in _edits(a, b, range(0, len(a), 5), range(0, len(b), 4)):
                self.assertTrue(x <= i <= p <= len(a))
                self.assertTrue(y <= j <= q <= len(b))
                self.assertEqual(a[x:i], b[y:j])
                x, y = p, q
            self.assertEqual(a[x:], b[y:])

    def test_real_location(self):
        r = audit(SAMPLES / "source.docx", SAMPLES / "intentional-loss.epub", ignore_title_page=True)
        self.assertEqual(r["missing_token_occurrences"], 5)
        self.assertEqual(r["text_change_count"], 1)
        self.assertEqual(r["changes"][0]["source"]["first"], "paragraph 3")
        self.assertEqual(r["changes"][0]["kind"], "removed")
        self.assertFalse(r["inventory_differences"])

    def test_title_only_ignored_when_requested(self):
        args = (SAMPLES / "source.docx", SAMPLES / "export.epub")
        self.assertTrue(audit(*args)["review_needed"])
        self.assertFalse(audit(*args, ignore_title_page=True)["review_needed"])

    def test_same_text_different_links(self):
        a = self.write("a.md", "Meet [us](https://original.example) now")
        b = self.write("b.html", '<p>Meet <a href="https://changed.example">us</a> now</p>')
        r = audit(a, b)
        self.assertTrue(r["exact_normalized_token_sequence_match"])
        self.assertTrue(r["review_needed"])
        self.assertFalse(r["structural_count_differences"])
        self.assertEqual(r["inventory_differences"][0]["feature"], "external_links")
        self.assertNotIn("example", json.dumps(r))
        self.assertIn("changed.example", json.dumps(audit(a, b, show_text=True)))

    def test_heading_level(self):
        a = self.write("a.md", "# Summary\n\nAn item")
        b = self.write("b.html", "<h2>Summary</h2><p>An item</p>")
        r = audit(a, b)
        self.assertTrue(r["review_needed"])
        self.assertEqual(r["inventory_differences"][0]["first_different_item"], 1)

    def test_body_and_structures(self):
        a = self.write("a.md", "# Intro\n\nHello **world**!\n\n![icon](picture.png)\n\nA | B\n---|---\nX | Y")
        b = self.write("b.htm", '<head><title>Other</title></head><nav>nav</nav><h1>Intro</h1>'
                       '<p>Hello <em>world</em>!</p><p hidden>hidden</p><script>alert(1)</script>'
                       '<img src="picture.png"><table><tr><th>A</th><th>B</th></tr>'
                       '<tr><td>X</td><td>Y</td></tr></table>')
        self.assertFalse(audit(a, b)["review_needed"])
        self.assertEqual(inspect(a).counts["tables"], 1)

    def test_footnote_changes(self):
        a = self.write("a.md", "Sea[^s].\n\n[^s]: Private note")
        b = self.write("b.html", '<p>Sea<a role="doc-noteref">1</a>.</p>'
                       '<aside role="doc-footnote">Other note<a role="doc-backlink">back</a></aside>')
        r = audit(a, b)
        self.assertTrue(r["exact_normalized_token_sequence_match"])
        self.assertEqual(r["inventory_differences"][0]["feature"], "note_bodies")
        self.assertNotIn("Private", json.dumps(r))

    def test_word_objects(self):
        p = self.path / "rich.docx"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("word/document.xml", f'''
              <w:document xmlns:w="{W[1:-1]}" xmlns:r="{R[1:-1]}"
                xmlns:a="{A[1:-1]}" xmlns:m="{M[1:-1]}"><w:body>
                <w:p><w:r><w:t>Intro</w:t></w:r><w:footnoteReference w:id="9"/>
                <w:hyperlink r:id="target"/><w:drawing><a:blip/></w:drawing></w:p>
                <w:del><w:p><w:r><w:t>Deleted</w:t></w:r></w:p></w:del>
                <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Value</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
                <m:oMath><m:t>x</m:t></m:oMath>
              </w:body></w:document>''')
            z.writestr("word/_rels/document.xml.rels", '<Relationships><Relationship Id="target" '
                       'Type="urn:x/hyperlink" Target="https://example.org" TargetMode="External"/></Relationships>')
            z.writestr("word/footnotes.xml", f'<w:footnotes xmlns:w="{W[1:-1]}"><w:footnote w:id="9">'
                       '<w:p><w:r><w:t>A footnote</w:t></w:r></w:p></w:footnote></w:footnotes>')
        d = inspect(p)
        self.assertEqual(d.notes, ["A footnote"])
        self.assertEqual(d.links, ["https://example.org"])
        self.assertEqual(d.counts, dict(tables=1, headings=0, equations=1, external_links=1,
                                        image_refs=1, note_refs=1))
        self.assertEqual([t for _, t in d.blocks], ["Intro", "Value"])

    def test_markdown_code_and_refs(self):
        a = self.write("a.md", "Title\n=====\n[site][url]\n[url]: https://example.com\n~~~\n# literal\n~~~\n")
        d = inspect(a)
        self.assertEqual(d.headings, [(1, "Title")])
        self.assertEqual(d.links, ["https://example.com"])
        self.assertEqual(d.blocks[-1][1], "# literal")

    def test_options_and_unicode(self):
        a = self.write("a.txt", "E\u0301té भारत 東京!")
        b = self.write("b.txt", "été  भारत\n東京")
        self.assertTrue(audit(a, b)["review_needed"])
        self.assertFalse(audit(a, b, ignore_case=True, ignore_punctuation=True)["review_needed"])
        self.assertEqual(list(tokenize("भारत 中文")), ["भारत", "中", "文"])

    def test_repetitions_and_order(self):
        a = self.write("a.txt", "aa aa bb cc")
        b = self.write("b.txt", "aa bb aa cc")
        self.assertEqual(audit(a, b)["missing_token_occurrences"], 0)
        self.assertGreater(audit(a, b)["text_change_count"], 0)
        c = self.write("c.txt", "aa bb cc")
        self.assertEqual(audit(a, c)["missing_token_occurrences"], 1)

    def test_unsupported_and_empty(self):
        for name, value in [("empty.txt", ""), ("blank.html", "<script>skip()</script>"),
                            ("madeup.xyz", "X"), ("broken.docx", "not a zip")]:
            p = self.write(name, value)
            with self.assertRaises(AuditError):
                audit(p, p)

    def test_text_gate(self):
        a = self.write("a.txt", "cat dog")
        b = self.write("b.txt", "cat")
        code, out, _ = self.command(a, b, "--min-retention", "50", "--json")
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["review_needed"])
        self.assertEqual(self.command(a, b, "--min-retention", "51")[0], 1)

    def test_gate_preserves_structural_review(self):
        a = self.write("a.md", "# Intro")
        b = self.write("b.md", "Intro")
        self.assertEqual(self.command(a, b, "--min-retention", "100")[0], 1)

    def test_batch(self):
        a = self.write("a.txt", "alpha")
        self.write("b.txt", "beta")
        f = self.write("batch.json", '[["a.txt","b.txt"],["a.txt","missing.txt"],["a.txt","a.txt"]]')
        code, out, _ = self.command("--batch", f, "--json")
        reports = json.loads(out)
        self.assertEqual(code, 2)
        self.assertEqual([r["pair"] for r in reports], [1, 2, 3])
        self.assertIn("error", reports[1])
        self.assertFalse(reports[2]["review_needed"])
        self.assertNotIn(a.name, out)
        self.assertNotIn("alpha", out)

    def test_batch_invalid(self):
        for val in ["{}", "[]", "[11]", '[["a",null]]', "{"]:
            f = self.write("batch.json", val)
            self.assertEqual(self.command("--batch", f)[0], 2)

    def test_representative_large_input(self):
        lines = [f"Sentence {i} is unique." for i in range(4000)]
        a = self.write("a.txt", "\n".join(lines))
        del lines[3546]
        del lines[25]
        b = self.write("b.txt", "\n".join(lines))
        r = audit(a, b)
        self.assertEqual(r["missing_token_occurrences"], 10)
        self.assertTrue(r["review_needed"])
        self.assertLess(len(r["changes"]), 5)

    def test_edits_leave_only_equal_spans(self):
        rng = random.Random(731)
        for length in [1, 15, 400, 900, 1800]:
            for _ in range(6):
                a = [rng.randrange(8) for _ in range(length)]
                b = a.copy()
                for _ in range(20):
                    pos = rng.randrange(len(b) + 1)
                    b[pos:pos + rng.randrange(8)] = [rng.randrange(9) for _ in range(rng.randrange(6))]
                last_a = last_b = 0
                for i, p, j, q, coarse in _edits(a, b):
                    self.assertGreaterEqual(i, last_a)
                    self.assertGreaterEqual(j, last_b)
                    self.assertEqual(a[last_a:i], b[last_b:j])
                    last_a, last_b = p, q
                self.assertEqual(a[last_a:], b[last_b:])

    def test_offline_no_change_for_equal_body_even_if_split(self):
        a = self.write("a.txt", "A simple sentence.")
        b = self.write("b.txt", "A simple\nsentence.")
        self.assertFalse(audit(a, b)["review_needed"])


if __name__ == "__main__":
    unittest.main()
