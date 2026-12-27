# A reproducible missing paragraph

These tiny files use original sample text. Pandoc 3.1.11.1 produced the two baseline documents with these commands.

~~~sh
pandoc source.md -o source.docx
pandoc source.docx -o export.epub --metadata title="Test publication"
~~~

The export added a title page. You can review that addition or skip explicitly marked EPUB title pages. The separate intentional-loss.epub was made by deleting one paragraph in a copy of the exported XHTML. The deletion was intentional. It was made after conversion.

From the repository root, after installation, run the example batch.

~~~sh
conversion-audit --batch examples/pairs.json --ignore-title-page --show-text
~~~

The baseline should pass. The modified copy should trigger review and locate five missing tokens at paragraph 3, including the full stop. The batch exits 1. Rebuilding the files may change timestamps, identifiers and converter-specific details.
