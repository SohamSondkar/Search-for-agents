"""Benchmark startup wrapper matching run-benchmark.sh default ENGINE_CMD."""

import argparse

import uvicorn

from app.config import settings


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the Search for Agents API server.")
    parser.add_argument("--host", default=settings.HOST, help="Bind host")
    parser.add_argument("--port", type=int, default=settings.PORT, help="Bind port")
    args = parser.parse_args()
    uvicorn.run("app.main:app", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
