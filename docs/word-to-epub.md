# Check a Word manuscript against an EPUB

A book can open normally and still be missing a sentence. This check starts with two documents, the final Word manuscript and the EPUB you plan to distribute. It compares their extracted text in reading order. Keep both files on your own device.

## Reproduce a missing paragraph

Use the [small sample book](../examples/pandoc) from the [project ZIP](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/archive/refs/heads/main.zip). After extraction, open docs/index.html and choose the files under examples/pandoc.

| Original | Export | What to check |
| --- | --- | --- |
| source.docx | export.epub | A generated title page appears in the export. Verify the title before skipping it. |
| source.docx | export.epub | Select **Options → Skip marked EPUB title pages**. The remaining content matches. |
| source.docx | intentional-loss.epub | Keep the same option. **Removed** shows five missing tokens in paragraph 3, including the full stop. |

The sentence in the third check is “The second paragraph matters.” We deleted it from a copy of the exported chapter to test whether the checker could locate the loss. The converter preserved it in the baseline.

## Review your book

1. Start with **Clear** to reset options. Choose your final DOCX as **Original** and the EPUB as **Export**. If you have only the published book, you need the source to check for omissions.
2. Inspect missing paragraphs, numbers, names, negations and units first. A single changed digit in a long book barely moves the overall percentage. A paragraph moved to another chapter may appear twice, once removed and once added.
3. Check added text. Cover pages, a title page or a generated contents list may be deliberate. Skip a title page only after confirming it is expected. The option works only for explicitly marked EPUB title pages.
4. Review the **Structure** findings. A heading can keep its text while changing level. A link can look identical while its destination changes. The first differing item is a starting point. Fix the earliest mismatch and compare again.
5. If the report combines a long stretch of text, compare a smaller section separately. If many reports are involved, see the [batch example](../examples/pairs.json) and the [command-line guide](guide.md).
6. Review layout in a reading app. Look at tables, equations, chapter breaks, image resolution and spacing. Identical counts of images or equations say nothing about the contents of those objects.

## Other checks before distribution

Use [EPUBCheck](https://www.w3.org/publishing/epubcheck/about/) for EPUB specification conformance. If you publish on Kindle, review Amazon's [Guide to Kindle Content Quality](https://kdp.amazon.com/en_US/help/topic/G200952510), including its guidance on missing content and links. This project does not certify compliance with any store's requirements.

To [report an incorrect comparison](https://github.com/samthakurs0464-dev/conversion-fidelity-audit/issues/new/choose), replace your private manuscript with a short invented example. Include the export tool, its version, the comparison settings and the difference you expected.
