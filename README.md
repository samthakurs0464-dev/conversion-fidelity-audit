# Conversion Fidelity Audit

Find text lost, added or reordered during a document conversion. Compare a Word manuscript with an EPUB, check a Markdown export against HTML, or run a batch of document checks in a build. Works offline on your own files.

## Try the offline app

1. [Download this repository as a ZIP](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/archive/refs/heads/main.zip) and extract it.
2. Open **docs/index.html** in a recent desktop browser. That single file contains the entire app. You can keep it on its own.
3. Select **Try an example** to see what happened to a field report. Then choose your original and exported files and press **Compare files**.

The app reads DOCX, EPUB, Markdown, HTML and plain text on your device. There is no sign-in, server, API key or usage fee. Review highlighted edits, print the results or export a JSON report. By default the JSON omits filenames, excerpts and link destinations. Printed reports include visible text.

## Python and automation

The Python package reads **DOCX, EPUB, Markdown, HTML and plain text** with the standard library. Install the optional PDF extra for PDFs with a text layer. Inputs stay on disk and are never modified.

### Try a known failure

Download the [source ZIP](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/archive/refs/heads/main.zip), extract it, and open a terminal inside the extracted folder with Python 3.10 or newer.

~~~sh
python -m pip install .
conversion-audit examples/pandoc/source.docx examples/pandoc/intentional-loss.epub --ignore-title-page --show-text
~~~

The second file has a deliberately deleted sentence. Expect exit code 1, five missing tokens including punctuation, and a finding at **paragraph 3**. Replace the second path with examples/pandoc/export.epub to see the baseline pass. Both EPUBs include a converter-generated title page. The flag skips explicitly marked title pages.

### Use your own files

~~~sh
conversion-audit manuscript.docx book.epub
conversion-audit notes.md page.html --json
conversion-audit --batch examples/pairs.json --ignore-title-page --json
~~~

To include PDF text extraction, install from this repository with **python -m pip install ".[pdf]"**. Image-only scans require OCR outside this tool.

~~~python
from conversion_fidelity_audit import audit

report = audit("manuscript.docx", "book.epub")
for edit in report["changes"]:
    print(edit["kind"], edit["source"], edit["output"])
~~~

Exit 0 means the configured checks passed. Exit 1 requests review. Exit 2 means at least one pair could not be compared. Text and URL excerpts require explicit opt-in with --show-text. Use trusted inputs and manifests.

## Interpretation

The retention percentage counts shared token occurrences regardless of order. A document can retain 100% of its words and still change their order, add content or redirect a link. Review the location ranges, heading levels, link destinations, note bodies and feature counts together.

Only supported structures are compared. The tool does not certify layout, image or formula identity, accessibility, or acceptance by any publishing platform. Markdown support is a subset. A converter may make intentional changes.

[Read the guide](docs/guide.md) · [Sample files](examples/pandoc) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
