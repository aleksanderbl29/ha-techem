"""Set the integration version in its manifest; run by semantic-release."""

import json
from pathlib import Path
import sys

MANIFEST = Path("custom_components/techem/manifest.json")


def main() -> None:
    version = sys.argv[1]
    manifest = json.loads(MANIFEST.read_text())
    manifest["version"] = version
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"Updated {MANIFEST} to version {version}")


if __name__ == "__main__":
    main()
