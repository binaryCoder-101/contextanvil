"""Write ``openapi.json``, the description of the API that the frontend's types are made from.

uv run --group demo python -m demo.api.export_openapi
"""

from __future__ import annotations

import json
from pathlib import Path

from demo.api.main import create_app
from demo.api.settings import Settings

OPENAPI_FILE = Path(__file__).parent / "openapi.json"


def openapi_text() -> str:
    """The description as text. It does not depend on this computer's settings."""
    return json.dumps(create_app(Settings()).openapi(), indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    OPENAPI_FILE.write_text(openapi_text(), encoding="utf-8")
    print(f"Wrote {OPENAPI_FILE}")


if __name__ == "__main__":
    main()
