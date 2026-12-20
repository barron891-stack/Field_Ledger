"""Write release/version.json from the grabber version."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from grabber import __version__

OUT = ROOT / "release" / "version.json"
PAYLOAD = {
    "version": __version__,
    "installer": "https://github.com/barron891-stack/PokeForce_Grabber/raw/master/release/PokeForceWikiGrabberSetup.exe",
    "page": "https://github.com/barron891-stack/PokeForce_Grabber",
    "notes": "Download the new installer from GitHub, then run it to update.",
}


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(PAYLOAD, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT} for version {__version__}")


if __name__ == "__main__":
    main()
