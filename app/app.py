import argparse
from pathlib import Path

from server import ShareServer

DEFAULT_PORT = 8888
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simple file upload/download")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_DIR)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.data.mkdir(parents=True, exist_ok=True)
    server = ShareServer((args.host, args.port), args.data.resolve())
    print(f"datashare on http://{args.host}:{args.port}  data: {args.data}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
