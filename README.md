# Conversion Fidelity Audit

**Compare a Word manuscript with its EPUB export or check Markdown against HTML.** Find missing paragraphs, edited numbers, reordered passages and links whose destinations changed while the visible words stayed the same.

[Download the offline app](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/releases/latest/download/Conversion-Fidelity-Audit.html) · [Releases](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/releases) · [Word to EPUB walkthrough](docs/word-to-epub.md) · [Python guide](docs/guide.md)

## Try it without installing anything

Open **Conversion-Fidelity-Audit.html** in a recent desktop browser and select **Try an example**. The example export changes 48 to 24, drops a sentence, adds an appendix, changes a heading level and redirects a link. Click a filter to inspect each kind of finding.

![The example report highlights 48 changing to 24 and the sentence missing from line 5.](docs/comparison.png)

For your own files, choose **Clear**, put the original on the left and the export on the right, then select **Compare files**. The app reads **DOCX, EPUB, Markdown, HTML and plain text**. The full app is also available as docs/index.html inside the [source ZIP](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/archive/refs/heads/main.zip).

- **Local and free.** No account, document uploads, API key, analytics or usage fee. The file works offline.
- **Share only what you intend.** JSON omits filenames, text excerpts and link destinations by default. Print includes the visible excerpts.
- **Check more than word counts.** A report can show 100% retention while a heading, the order of a sentence or a hyperlink has changed. Review the findings even at 100%.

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

Retention counts how many original tokens are still present, including repetitions. For example, losing one of two identical sentences removes one copy of each of its words. A move can appear as a removal and an addition. The app compares supported structures in common, so a plain text comparison cannot verify headings or link destinations.

Only supported structures are compared. The tool does not certify layout, image or formula identity, accessibility, or acceptance by any publishing platform. Markdown support is a subset. A converter may make intentional changes.

## Help improve the checker

Found an omission or a false alarm? [Report an incorrect comparison](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/issues/new/choose) with a short invented example, the converter and the settings. Keep personal manuscripts and private reports out of public issues.

[Read the guide](docs/guide.md) · [Sample files](examples/pandoc) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
