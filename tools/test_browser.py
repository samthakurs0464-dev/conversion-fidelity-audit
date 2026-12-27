"""End-to-end checks against the distributed HTML file, opened directly from disk."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "examples" / "pandoc"


def payload(name, data):
    return {"name": name, "mimeType": "application/octet-stream",
            "buffer": data.encode("utf-8") if isinstance(data, str) else data}


def export(page, include=False):
    page.click("#download")
    expect(page.locator("#includeText")).not_to_be_checked()
    if include:
        page.check("#includeText")
    with page.expect_download() as event:
        page.click('#exportDialog button[value="export"]')
    download = event.value
    assert download.suggested_filename == "conversion-audit.json"
    return json.loads(download.path().read_text(encoding="utf-8"))


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.viewport_size


def check(page, captures):
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))
    page.on("request", lambda req: failures.append(req.url) if req.url.startswith(("http:", "https:")) else None)
    page.set_default_timeout(8000)
    page.goto((ROOT / "docs" / "index.html").as_uri())
    loc = page.locator
    click = page.click
    expect(loc("#run")).to_be_disabled()
    check_width(page)
    if captures:
        captures.mkdir(exist_ok=True, parents=True)
        page.screenshot(path=captures / "desktop.png", full_page=True)
    click("#guide")
    expect(loc("#guideDialog")).to_be_visible()
    page.keyboard.press("Escape")
    click("#example")
    expect(loc("#reportHeading")).to_have_text("Review changes")
    expect(loc("#retention")).to_have_text("81.5%")
    expect(loc("#missing")).to_have_text("10")
    expect(loc("#added")).to_have_text("5")
    expect(loc("#structures")).to_have_text("2")
    expect(loc("#findings article")).to_have_count(5)
    expect(loc("#findings .minus").first).to_have_text("48")
    expect(loc("#findings .plus").first).to_have_text("24")
    expect(loc("#findings article").nth(1).locator("mark")).to_have_text(
        "A second observer checked each marker at low tide.")
    check_width(page)
    if captures:
        clip = page.evaluate("""() => {
          const report = document.querySelector('#report').getBoundingClientRect();
          const card = document.querySelectorAll('article')[1].getBoundingClientRect();
          return {x:report.left-24,y:report.top+scrollY-24,width:report.width+48,
                  height:card.bottom-report.top+32};
        }""")
        page.screenshot(path=captures / "comparison.png", full_page=True, clip=clip)
    click('[data-filter="structure"]')
    expect(loc("#findings article")).to_have_count(2)
    expect(loc("#findings")).to_contain_text("https://example.org/archive")
    redacted = export(page)
    assert not redacted["containsExcerpts"]
    assert len(redacted["changes"]) == 3
    assert "excerpt" not in json.dumps(redacted)
    for private in ["coast.md", "https://", "observer", "dusk", "Survey"]:
        assert private not in json.dumps(redacted)
    full = export(page, True)
    assert "example.org/register" in json.dumps(full)
    assert full["changes"][0]["output"]["excerpt"] == "24"
    assert not export(page)["containsExcerpts"]
    click('[data-filter="all"]')
    print("Example, filters and JSON exports passed")
    for width in (320, 375, 768, 1024):
        page.set_viewport_size({"width": width, "height": 840})
        check_width(page)
        if captures and width == 375:
            page.screenshot(path=captures / "mobile.png", full_page=True)
    click("#swap")
    expect(loc("#report")).to_be_hidden()
    expect(loc("#left .filename")).to_have_text("coast.html")
    click("#run")
    expect(loc("#added")).to_have_text("10")
    click("#clear")
    expect(loc("#findings")).to_be_empty()
    expect(loc("#teaser")).to_be_visible()
    page.set_input_files("#input0", SAMPLES / "source.docx")
    page.set_input_files("#input1", SAMPLES / "export.epub")
    click("#run")
    expect(loc("#report")).to_be_visible()
    expect(loc("#reportHeading")).to_have_text("Review changes")
    click("#settings")
    page.check("#ignoreTitle")
    click('#optionsDialog button[value="save"]')
    expect(loc("#reportHeading")).to_have_text("No differences detected")
    expect(loc("#retention")).to_have_text("100%")
    page.set_input_files("#input1", SAMPLES / "intentional-loss.epub")
    click("#run")
    expect(loc("#missing")).to_have_text("5")
    expect(loc(".finding .label").first).to_contain_text("Paragraph 3")
    print("Mobile widths, swapping and real DOCX to EPUB checks passed")
    page.set_input_files("#input1", payload("invalid.epub", b"bad"))
    click("#run")
    expect(loc("#error")).to_be_visible()
    expect(loc("#report")).to_be_hidden()
    click("#clear")
    page.set_input_files("#input0", payload("secret.html",
        '<p>Read <a href="https://example.org/book">the book</a></p>'
        '<img src="https://example.org/omitted.jpg"><script>document.title="wrong"</script>'))
    page.set_input_files("#input1", payload("out.html",
        '<p>Read <a href="https://example.org/changed">the book</a></p><img src="other.jpg">'))
    click("#run")
    expect(loc("#report")).to_be_visible()
    expect(loc("#retention")).to_have_text("100%")
    expect(loc("#structures")).to_have_text("1")
    expect(loc("#reportHeading")).to_have_text("Review changes")
    assert page.title().startswith("Conversion Fidelity Audit")
    expect(loc("#findings a, #findings img, #findings script")).to_have_count(0)
    page.set_input_files("#input0", payload("unicode.txt", "Café. नमस्ते 世界"))
    page.set_input_files("#input1", payload("other.txt", "CAFE\u0301 नमस्ते 世界"))
    click("#settings")
    page.check("#ignoreCase")
    page.check("#ignorePunct")
    click('#optionsDialog button[value="save"]')
    expect(loc("#optionCount")).to_have_text("2")
    click("#run")
    expect(loc("#reportHeading")).to_have_text("No differences detected")
    expect(loc("#report")).to_be_visible()
    click("#remove0")
    expect(loc("#run")).to_be_disabled()
    expect(loc("#findings")).to_be_empty()
    click("#clear")
    page.set_input_files("#input0", payload("source.txt", "water blue sky"))
    page.set_input_files("#input1", payload("export.txt", "blue water sky"))
    click("#run")
    expect(loc("#reportHeading")).to_have_text("Review changes")
    expect(loc("#report")).to_be_visible()
    expect(loc("#retention")).to_have_text("100%")
    lines = [f"The recorder found {i} birds near the shore." for i in range(4)]
    page.set_input_files("#input0", payload("lines.txt", "\n".join(lines)))
    page.set_input_files("#input1", payload("short.txt", "\n".join(lines[:1] + lines[2:])))
    click("#run")
    expect(loc("#findings mark")).to_have_text(lines[1])
    expect(loc("#findings .label").first).to_have_text("Original · Line 2")
    click("#swap")
    click("#run")
    expect(loc("#findings mark")).to_have_text(lines[1])
    expect(loc("#findings .label").last).to_have_text("Export · Line 2")
    assert not failures, failures
    print("Invalid archives, changed link, Unicode, reordering and offline checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path, help="Save example views for visual review")
    args = parser.parse_args()
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 960}, offline=True)
            check(page, args.screenshots)
        finally:
            browser.close()
