"""Read-only PT32 TCP probe using Python 3.11+ and the standard library."""

import argparse
import asyncio
from dataclasses import asdict
import importlib
import json
from pathlib import Path
import sys
import types

PACKAGE = Path(__file__).resolve().parents[1] / "custom_components/pt32_wifi"
namespace = types.ModuleType("pt32_probe_client")
namespace.__path__ = [str(PACKAGE)]
sys.modules[namespace.__name__] = namespace
protocol = importlib.import_module("pt32_probe_client.protocol")
transport = importlib.import_module("pt32_probe_client.transport")


async def main(host, port):
    async with transport.LocalTransport(host, port).session() as session:
        frame = await session.exchange(protocol.READ_STATUS)
        result = asdict(protocol.decode_status(frame.payload))
        result["raw_payload"] = frame.payload.hex()
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--port", type=int, default=4000)
    arguments = parser.parse_args()
    try:
        asyncio.run(main(arguments.host, arguments.port))
    except protocol.PT32Error as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1) from error
