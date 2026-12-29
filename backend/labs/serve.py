"""Run one lab: ``python -m labs.serve store --port 8201 [--fixed]``."""

import argparse

import uvicorn

from labs import LABS, load


def main() -> None:
    p = argparse.ArgumentParser(prog="labs.serve")
    p.add_argument("lab", choices=LABS)
    p.add_argument("--port", type=int, default=None, help="default: 8201 for the first lab up to 8209")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--fixed", action="store_true", help="serve the repaired state")
    a = p.parse_args()
    port = a.port or 8201 + LABS.index(a.lab)
    print(f"{a.lab} ({'fixed' if a.fixed else 'defective'}) on http://{a.host}:{port}", flush=True)
    uvicorn.run(load(a.lab)(fixed=a.fixed), host=a.host, port=port, log_level="warning", server_header=False,
                proxy_headers=False, timeout_graceful_shutdown=1)


if __name__ == "__main__":
    main()
