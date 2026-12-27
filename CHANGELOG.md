# Changes

## 0.2.1

When two paragraphs have the same opening, a deletion or insertion could highlight part of each paragraph. Both interfaces now prefer complete blocks or sentences when shifting the highlight preserves every matched token. Includes regression tests for repeated openings, punctuation and block boundaries, plus a [Word to EPUB walkthrough](docs/word-to-epub.md).

## 0.2.0

First public version. Adds localized text differences, a structural inventory, Markdown and HTML readers, optional PDF text extraction, privacy-conscious JSON, batch checks, configurable comparison options and regression tests. Includes an original Word-to-EPUB example with a controlled text deletion.

The standalone browser app compares DOCX, EPUB, Markdown, HTML and text files offline. Includes an interactive example, side-by-side highlights, structure checks, print and optional JSON excerpts.
