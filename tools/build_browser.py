"""Assemble a single offline file using the standard library."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
DEST = ROOT / "docs" / "index.html"


def build():
    template = (WEB / "shell.html").read_text(encoding="utf-8")
    notice = (ROOT / "LICENSE").read_text(encoding="utf-8").strip()
    if "--" in notice:
        raise ValueError("License cannot be embedded as an HTML comment")
    template = template.replace("<!doctype html>", "<!doctype html>\n<!--\n" + notice + "\n-->")
    examples = [(ROOT / "examples" / ("coast." + ext)).read_text(encoding="utf-8")
                for ext in ("md", "html")]
    sample = "const demoInput = " + json.dumps(examples).replace("<", "\\u003c") + ";"
    for name, part in [("STYLE", "styles.css"), ("READERS", "readers.js"),
                       ("COMPARE", "compare.js"), ("SAMPLE", None), ("APP", "app.js")]:
        marker = "/* " + name + " */"
        data = (WEB / part).read_text(encoding="utf-8") if part else sample
        if template.count(marker) != 1 or "</script" in data.lower() or "</style" in data.lower():
            raise ValueError("Invalid template or embedded source for " + name)
        template = template.replace(marker, data.rstrip())
    return template.encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail if the committed app is stale")
    args = parser.parse_args()
    output = build()
    if args.check:
        if not DEST.exists() or DEST.read_bytes() != output:
            raise SystemExit("Rebuild docs/index.html with python tools/build_browser.py")
    else:
        DEST.parent.mkdir(exist_ok=True)
        DEST.write_bytes(output)
    print("docs/index.html ·", len(output), "bytes")
