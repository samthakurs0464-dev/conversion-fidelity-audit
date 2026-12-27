# Contributing

Start with a real conversion you can reproduce. A useful issue describes the source format, converter version, expected result, observed finding and the smallest invented example that demonstrates the problem. Never attach a private manuscript or a report containing personal information.

To run the Python tests from the project root, use Python 3.10 or later.

~~~sh
python -m pip install -e .
python -m unittest discover -s tests -v
~~~

Every change to the comparison logic should include a focused test. Keep a control case where the conversion preserves the content and a second case with one intentional change. Explain any difference that remains ambiguous. Prefer generated fixtures or short original text with clear redistribution rights.

Improvements that would help include more export examples from real publishing tools, better support for localized Word heading styles and tests for complex footnotes. Please describe the workflow you are trying to support. AI assistance is welcome with review and testing by the contributor.

## Browser development

Edit source files in web/ and the sample pair in examples/coast.md and examples/coast.html. Rebuild the self-contained docs/index.html and commit the result. No Node package installation is required.

~~~sh
python tools/build_browser.py
python tools/build_browser.py --check
python -m pip install -e ".[browser-test]"
python -m playwright install --only-shell chromium
python tools/test_browser.py
~~~

The end-to-end suite opens the generated HTML from disk in an offline browser context. Add --screenshots captures to save views of the synthetic example. The GitHub workflow runs both suites and keeps sample screenshots for five days. Never use a personal manuscript in screenshots or test fixtures.

## Releases

For a new version, update pyproject.toml, the package version, the browser footer and CHANGELOG.md, then rebuild the app. Set VERSION to the new three-part version in the release commit. On a push to main in the original repository, a change to VERSION or .github/release-notes.md in the final commit triggers packaging. Correcting the release notes can retry an unpublished version after a runner outage. The publication job runs only after the browser checks and all Python jobs pass. It publishes the tested commit as a GitHub Release with the HTML file, wheel, source distribution and checksums. Existing tags and releases are never overwritten. No package registry credentials are needed.
