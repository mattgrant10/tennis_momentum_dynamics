"""Acquire immutable demo sources; never replace mismatched existing files."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest = json.loads((ROOT / "configs/demo_sources.json").read_text())
    revision = manifest["archive_revision"]
    for source in manifest["sources"]:
        path = ROOT / source["path"]
        if path.exists():
            payload = path.read_bytes()
        else:
            url = (
                "https://raw.githubusercontent.com/Aneeshers/tennis-sackmann-archive/"
                f"{revision}/{source['archive_path']}"
            )
            with urlopen(url, timeout=90) as response:
                payload = response.read()
        if hashlib.sha256(payload).hexdigest() != source["sha256"]:
            raise ValueError(f"Source hash mismatch; refusing to replace {source['path']}")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as handle:
                handle.write(payload)
        print(f"Verified: {source['path']}")


if __name__ == "__main__":
    main()
