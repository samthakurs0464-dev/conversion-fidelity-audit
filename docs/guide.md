# Check an export

Put the original document first. Retention answers how much of the original vocabulary, counted with repetition, is still present. Reversing the two paths changes that question.

For a complete example, [check a Word manuscript against an EPUB](word-to-epub.md).

## Browser comparison

Open the downloaded docs/index.html in a recent browser with JavaScript enabled. Use **Try an example** to compare two invented field reports, or drop a pair of files on the original file picker. Check the order and use the arrows to swap if needed. Choose **Compare files**. With the example, look for 48 becoming 24, a missing sentence, a new appendix, a changed heading level and a different link target.

**Options** can skip explicitly marked EPUB title pages and ignore case or punctuation. Using an option may hide a real change. Use **Coverage and limitations** to see enabled options, the features both readers can compare and any warnings. **Clear** removes both files and the comparison from the page and resets options. The page does not save document data to local storage. Saved downloads and printed reports remain on your device.

Use a current Chromium-based browser for the tested path. DOCX and EPUB require built-in raw deflate decompression. The reader supports ordinary single-volume stored or deflated ZIP entries, UTF-8 part names and UTF-8 text. ZIP64 and encrypted archives are unsupported. The browser has the same nominal file, text and token limits as the Python package. It counts extracted length in UTF-16 code units. Large documents may take time or use significant memory.

The browser JSON schema is conversion-audit/browser-1. Each text change carries zero-based token ranges with exclusive ends, locations and optional context. The report contains the first 200 text regions and the first mismatches for supported inventories. Filters affect only the on-screen view. Print includes all reported findings with visible excerpts. JSON includes private excerpts only when explicitly selected for that download. Counts and locations can still be sensitive.

For automation use the Python schema below. Both interfaces compare shared tokens and structure. They may align repeated passages differently. The browser uses bounded longest-common-subsequence matching, browser markup parsing and Unicode lowercasing. Python uses a bounded sequence matcher, its own parsers and case folding. For example, ignoring case can treat German sharp S differently. Compare results from the same interface when tracking changes over time.

## Run Python locally

From an extracted copy of this repository, run these commands in a terminal. An isolated Python environment is convenient but optional.

~~~sh
python -m venv .venv
~~~

On Windows PowerShell, use the interpreter directly.

~~~powershell
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\conversion-audit.exe examples/pandoc/source.docx examples/pandoc/export.epub --ignore-title-page
~~~

On macOS or Linux, use the environment's bin directory.

~~~sh
.venv/bin/python -m pip install .
.venv/bin/conversion-audit examples/pandoc/source.docx examples/pandoc/export.epub --ignore-title-page
~~~

Use the same interpreter and replace the final dot in the install command with ".[pdf]" to add PDF text extraction. Installation can require a connection to obtain build tools or optional dependencies. A comparison makes no network requests.

An entirely offline alternative for the standard-library formats needs only Python. From the repository root, set PYTHONPATH to src and use the module directly.

~~~powershell
$env:PYTHONPATH = "src"
python -m conversion_fidelity_audit examples/pandoc/source.docx examples/pandoc/export.epub --ignore-title-page
~~~

~~~sh
PYTHONPATH=src python3 -m conversion_fidelity_audit examples/pandoc/source.docx examples/pandoc/export.epub --ignore-title-page
~~~

## Review a finding

1. Inspect the source location and surrounding text. Paragraphs, blocks, spine positions, pages and lines start at 1. Word table paragraphs count too. A spine position is a reading-order entry, which can differ from a chapter number.
2. Check whether the change was intended. A new title page or smart quotes often warrant a quick review. For the sample files, the explicitly marked title page can be ignored.
3. Compare the structural findings even if retention is high. Follow changed links manually only if you trust the destination.
4. Fix the source or converter and run the pair again. Retain a minimal, authorized example as a regression test.

## CLI options

| Option | Behavior |
| --- | --- |
| --json | Machine-readable output, including counts, limits and findings. |
| --show-text | Include normalized text excerpts and changed target details. These can contain confidential text. |
| --ignore-title-page | Ignore only EPUB elements explicitly marked as titlepage. |
| --ignore-case | Apply Unicode case folding to text, headings and notes. Link targets remain exact. |
| --ignore-punctuation | Skip Unicode punctuation tokens. Underscores inside words are retained. |
| --min-retention P | Use a percentage from 0 to 100 to gate text changes. Changes in compared structures still request review. |
| --batch FILE | Process a trusted local JSON list of up to 500 source/output path pairs. Relative paths resolve beside the manifest. See [the example](../examples/pairs.json). |

Without a threshold, additions, removals, replacements, changes of order and structural changes all request review. With a threshold, additions or reordering alone can pass even at 100. The JSON field review_needed always reports the strict result. The separate gate_failed field is included when a threshold is used. Thresholds can hide material changes. Keep strict mode for publication checks.

A batch continues past individual input errors. It returns 2 for any unreadable pair, otherwise 1 for any failed gate and 0 if all pass. The report uses one-based pair numbers. Correct invalid command syntax or an invalid manifest before parsing output. These errors go to stderr with status 2.

## Use as a library

~~~python
from conversion_fidelity_audit import AuditError, audit, compare, inspect

try:
    source = inspect("book.docx")
    for path in ("book.epub", "book.html"):
        report = compare(source, inspect(path), ignore_case=True)
        print(path, report["review_needed"], report["text_change_count"])
except AuditError as error:
    print("Unable to compare", error)
~~~

The audit function takes two paths and the same boolean options as the CLI, using underscores. The compare function works on extracted Document objects. Apply ignore_title_page at inspection time. The CLI-only retention gate does not change library results.

## Reading the Python JSON report

Schema version 2 uses a single object, or an array of objects in batch mode. Each successful result includes source_format, output_format, source_tokens, output_tokens, missing_token_occurrences, added_token_occurrences, source_token_retention_percent, exact_normalized_token_sequence_match, review_needed, options and limitations. An unsuccessful comparison has an error field and no passing result.

The tokenizer applies NFC normalization, keeps combining marks with words, separates individual Han characters and counts punctuation unless ignored. Whitespace between tokens is ignored. Tokenization is language-independent and does not implement natural-language word segmentation. For each token, count the smaller of the two frequencies, sum the counts and divide by the source token count. Repeated text is counted repeatedly. Empty supported text gives an error.

The changes array contains up to 200 ordered edit regions. text_change_count counts all regions and truncated indicates omitted findings. Each side has zero-based start and exclusive end token offsets, with first and last location labels for a nonempty range. When including excerpts, each side carries up to 48 normalized tokens plus up to eight nearby tokens in each direction. When an insertion or deletion can slide over identical text, both interfaces look up to 256 tokens either way for complete block or sentence boundaries. Repeated passages can still have several valid alignments. The Python reader uses exact matching windows, ordered anchors and a bounded local sequence matcher. Large uncertain gaps have coarse set to true.

The compared_features field limits the scope of structural_count_differences. The inventory_differences field identifies the first differing item for each changed sequence of heading levels and text, external link targets, or note bodies. Insertions shift later items. An equal count by itself cannot rule out a replacement. Supported link schemes are HTTP, HTTPS, protocol-relative and mailto. Links are never visited.

## Format limits

| Format | Coverage and limitations |
| --- | --- |
| DOCX | Common WordprocessingML main-body paragraphs and table text, explicit heading styles, drawing references, link relationships, Word math counts, footnotes and endnotes. Excludes headers, footers, floating text boxes, legacy images, tracked deletions and formula contents. Complex fields and revisions may differ. |
| EPUB | One package, UTF-8 XML, linear XHTML in reading order. Excludes navigation, marked non-linear content and encryption metadata. An EPUB with obfuscated fonts may be rejected. Marked notes are inventoried separately. |
| HTML | Common blocks and inline text, headings, links, images, tables, MathML counts and marked notes. Skips script, style, navigation, templates and hidden elements. No visual rendering or CSS interpretation. |
| Markdown | Common headings, lists, emphasis, code, simple links, images, pipe tables and single-line notes. Nested markup, escaped delimiters, raw HTML, math, multiline constructs and extensions may produce extra findings. |
| TXT | UTF-8 lines. Text only. |
| PDF | Optional Python reader. Extracted page text only. No OCR, encrypted PDFs or checks of page appearance. Headers, columns, hyphenation and reading order can affect the result. |

Stick to trusted inputs. Python limits each file to 100 MiB, individual XML parts to 12 MiB and total expanded archive size to 100 MiB. It limits plain markup to 8 MB, extracted body text to 8 million characters, files to 100,000 blocks and comparisons to 300,000 tokens per side. Other resource demands vary with the documents. See [safe handling](../SECURITY.md).
