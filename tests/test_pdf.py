"""Build an original, tiny text-layer PDF without PDF generation dependencies."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from conversion_fidelity_audit import audit, AuditError


def pdf(text):
    content = b"BT /F1 14 Tf 72 700 Td (" + text + b") Tj ET"
    parts = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources "
        b"<< /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
    ]
    data = b"%PDF-1.4\n"
    offsets = []
    for i, part in enumerate(parts, 1):
        offsets.append(len(data))
        data += b"%d 0 obj\n" % i + part + b"\nendobj\n"
    end = len(data)
    data += b"xref\n0 6\n0000000000 65535 f \n"
    for offset in offsets:
        data += b"%010d 00000 n \n" % offset
    return data + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % end


class PDF(unittest.TestCase):
    def test_optional_reader(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder) / "original.txt", Path(folder) / "copy.pdf"
            a.write_text("Word by word", encoding="utf-8")
            b.write_bytes(pdf(b"Word by word"))
            if not importlib.util.find_spec("pypdf"):
                with self.assertRaisesRegex(AuditError, "pdf extra"):
                    audit(a, b)
                return
            self.assertFalse(audit(a, b)["review_needed"])
            b.write_bytes(pdf(b"Word word"))
            result = audit(a, b)
            self.assertEqual(result["missing_token_occurrences"], 1)
            self.assertEqual(result["source_token_retention_percent"], 66.6667)
            b.write_bytes(pdf(b""))
            with self.assertRaises(AuditError):
                audit(a, b)
