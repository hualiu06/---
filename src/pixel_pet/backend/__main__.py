from __future__ import annotations

import argparse
from collections.abc import Sequence

from .app import run, run_server


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Pixel Pet standalone backend")
    parser.add_argument("--server", action="store_true", help="start the local TCP simulator")
    parser.add_argument("--host", default="127.0.0.1", help="TCP bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="TCP bind port (default: 8765; 0 = auto)")
    args = parser.parse_args(argv)
    return run_server(args.host, args.port) if args.server else run()


if __name__ == "__main__":
    raise SystemExit(main())
