"""Start the proxy: ``python -m contextanvil.proxy --config contextanvil.yaml --port 8787``."""

from __future__ import annotations

import argparse
import importlib
import os
from collections.abc import Sequence
from typing import Any

from contextanvil.config import AssemblerConfig
from contextanvil.errors import ContextAnvilError
from contextanvil.proxy.app import LOCAL_HOSTS, create_app

KEY_VARIABLE = "CONTEXTANVIL_PROXY_KEY"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m contextanvil.proxy")
    parser.add_argument("--config", help="YAML file with the assembler's settings")
    parser.add_argument("--host", default="127.0.0.1", help="default: only this computer")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args(argv)
    api_key = os.environ.get(KEY_VARIABLE) or None
    if args.host not in LOCAL_HOSTS and api_key is None:
        parser.error(
            f"--host {args.host} lets other computers use your provider keys; "
            f"set {KEY_VARIABLE} to a secret that callers must send"
        )
    try:
        config = AssemblerConfig.from_yaml(args.config) if args.config else None
        app = create_app(config, api_key=api_key)
    except ContextAnvilError as exc:
        parser.error(str(exc))
    uvicorn: Any = importlib.import_module("uvicorn")
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
