"""Validate the release marker and version sources before packaging."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def version():
    value = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", value):
        raise ValueError("VERSION must contain a three-part version")
    patterns = {
        "pyproject.toml": f'version = "{value}"',
        "src/conversion_fidelity_audit/__init__.py": f'__version__ = "{value}"',
        "docs/index.html": f"<footer>Conversion Fidelity Audit {value} ",
        "CHANGELOG.md": f"## {value}\n",
    }
    for path, expected in patterns.items():
        if expected not in (ROOT / path).read_text(encoding="utf-8"):
            raise ValueError("Check version in " + path)
    return value


if __name__ == "__main__":
    try:
        print(version())
    except ValueError as error:
        sys.exit(str(error))
