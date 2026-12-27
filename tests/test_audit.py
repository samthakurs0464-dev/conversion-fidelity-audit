import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO

from conversion_fidelity_audit import audit, inspect, AuditError
from conversion_fidelity_audit.cli import main

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CONTAINER = '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/package.opf"/></rootfiles></container>'
OPF = '<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="a" href="a.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="a"/></spine></package>'

def create_docx(path, broken=False):
    body = '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Chapter One</w:t></w:r></w:p><w:p><w:r><w:t>The original text remains intact.</w:t></w:r></w:p><w:p><w:r><w:t>The second paragraph matters.</w:t></w:r></w:p>'
    if broken:
        body += '<w:p><w:r><w:t>Extra text.</w:t></w:r></w:p>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{WORD_NS}"><w:body>{body}</w:body></w:document>')

def create_epub(path, body='<h1>Chapter One</h1><p>The original text remains intact.</p><p>The second paragraph matters.</p>', opf=OPF):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", CONTAINER)
        z.writestr("OEBPS/package.opf", opf)
        z.writestr("OEBPS/a.xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml"><body>{body}</body></html>')

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.docx = self.root / "source.docx"
        self.epub = self.root / "output.epub"
        create_docx(self.docx)

    def tearDown(self):
        self.tmp.cleanup()

    def test_clean(self):
        create_epub(self.epub)
        r = audit(self.docx, self.epub)
        self.assertFalse(r["review_needed"])
        self.assertEqual(r["source_token_retention_percent"], 100)
        self.assertTrue(r["exact_normalized_token_sequence_match"])

    def test_loss_and_heading_change(self):
        create_epub(self.epub, '<p>Chapter One</p><p>The original text remains intact.</p>')
        r = audit(self.docx, self.epub)
        self.assertTrue(r["review_needed"])
        self.assertGreater(r["missing_token_occurrences"], 0)
        self.assertEqual(r["structural_count_differences"], [{"feature":"headings","source":1,"output":0}])

    def test_inline_markup_does_not_split(self):
        create_epub(self.epub, '<h1>Chapter One</h1><p>The ori<em>ginal</em> text remains intact.</p><p>The second paragraph matters.</p>')
        self.assertFalse(audit(self.docx, self.epub)["review_needed"])

    def test_reordered_words(self):
        a, b = self.root/"a.txt", self.root/"b.txt"
        a.write_text("first second", encoding="utf-8"); b.write_text("second first", encoding="utf-8")
        r = audit(a,b)
        self.assertEqual(r["source_token_retention_percent"], 100)
        self.assertTrue(r["review_needed"])

    def test_default_no_tokens(self):
        create_epub(self.epub, "<p>Only one sentence.</p>")
        self.assertNotIn("missing_token_examples", audit(self.docx, self.epub))
        self.assertIn("missing_token_examples", audit(self.docx, self.epub, show_text=True))

    def test_real_pandoc_fixtures(self):
        fixture = Path(__file__).resolve().parents[1] / "examples" / "pandoc"
        ok = audit(fixture / "source.docx", fixture / "export.epub")
        lossy = audit(fixture / "source.docx", fixture / "intentional-loss.epub")
        self.assertEqual(ok["missing_token_occurrences"], 0)
        self.assertGreater(lossy["missing_token_occurrences"], 0)
        self.assertGreater(ok["source_token_retention_percent"], lossy["source_token_retention_percent"])

    def test_empty_fail_closed(self):
        create_epub(self.epub, "<p/>")
        with self.assertRaises(AuditError): audit(self.docx, self.epub)

    def test_duplicate_members_rejected(self):
        create_epub(self.epub)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with zipfile.ZipFile(self.epub, "a") as z: z.writestr("OEBPS/a.xhtml", "<x/>")
        with self.assertRaises(AuditError): inspect(self.epub)

    def test_external_manifest_rejected(self):
        create_epub(self.epub, opf=OPF.replace("a.xhtml", "https://example.com/a.xhtml"))
        with self.assertRaises(AuditError): inspect(self.epub)

    def test_broken_spine_rejected(self):
        create_epub(self.epub, opf=OPF.replace('idref="a"', 'idref="missing"'))
        with self.assertRaises(AuditError): inspect(self.epub)

    def test_dtd_rejected(self):
        create_epub(self.epub, opf='<!DOCTYPE x [<!ENTITY a "text">]>' + OPF)
        with self.assertRaises(AuditError): inspect(self.epub)

    def test_cli_exit_codes_and_json(self):
        create_epub(self.epub)
        stream = StringIO()
        with redirect_stdout(stream):
            self.assertEqual(main([str(self.docx), str(self.epub), "--json"]), 0)
        self.assertFalse(json.loads(stream.getvalue())["review_needed"])
        create_epub(self.epub, "<p>different</p>")
        with redirect_stdout(StringIO()):
            self.assertEqual(main([str(self.docx), str(self.epub)]), 1)
        with redirect_stderr(StringIO()):
            self.assertEqual(main(["unknown.docx", str(self.epub)]), 2)

    def test_input_unchanged(self):
        create_epub(self.epub)
        before = self.docx.read_bytes(), self.epub.read_bytes()
        audit(self.docx, self.epub)
        self.assertEqual(before, (self.docx.read_bytes(), self.epub.read_bytes()))

if __name__ == "__main__":
    unittest.main()
