"""Joins the browser of Hermes to the rest of its LXC, one fixed address at a time (ADR-0094, #290).

The browser container of the hermes LXC sits on an internal Docker network,
with no route out. Two copies of this relay, on that network and the LXC's,
are its only links: every connection one accepts is joined, byte for byte,
to its one upstream address, whatever the client sends.

- browser-relay: the browser's way out, to the egress proxy's browse port. It
  reads nothing and decides nothing: Squid allows a host or denies it, so even
  code that takes the browser over reaches only the hosts of hermes's browse
  list and its temporary list, never the OpenAI API or Telegram Hermes reaches.
- browser-mcp: Hermes's way to the browser's MCP server, so Hermes stays off
  the internal network and the browser never reaches Hermes's container.

Stdlib only, run with the Python of the Hermes image:

    hermes-browser-relay.py --listen 0.0.0.0:3128 --upstream 192.168.0.206:3130
"""

import argparse
import asyncio
import contextlib
import logging
import sys

log = logging.getLogger("hermes-browser-relay")
_CHUNK = 65536


def _address(value: str) -> tuple[str, int]:
    host, _, port = value.rpartition(":")
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise argparse.ArgumentTypeError(f"not an address with a port: {value!r}")
    return host, int(port)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--listen", type=_address, required=True, help="HOST:PORT to accept on")
    parser.add_argument("--upstream", type=_address, required=True, help="HOST:PORT to relay to")
    return parser.parse_args(argv)


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Copies until the end of the stream, then closes the writing side."""
    try:
        while data := await reader.read(_CHUNK):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        with contextlib.suppress(ConnectionError, OSError):
            if writer.can_write_eof():
                writer.write_eof()


async def _close(writer: asyncio.StreamWriter) -> None:
    writer.close()
    with contextlib.suppress(ConnectionError, OSError):
        await writer.wait_closed()


async def serve(
    listen_host: str, listen_port: int, upstream_host: str, upstream_port: int
) -> asyncio.Server:
    """Starts relaying every connection to the upstream address; returns the server."""

    async def handle(client_reader, client_writer):
        try:
            upstream_reader, upstream_writer = await asyncio.open_connection(
                upstream_host, upstream_port
            )
        except OSError as error:
            log.warning("cannot reach %s:%s: %s", upstream_host, upstream_port, error)
            await _close(client_writer)
            return
        try:
            await asyncio.gather(
                _pipe(client_reader, upstream_writer), _pipe(upstream_reader, client_writer)
            )
        finally:
            await _close(upstream_writer)
            await _close(client_writer)

    return await asyncio.start_server(handle, listen_host, listen_port)


async def _main(args: argparse.Namespace) -> None:
    server = await serve(*args.listen, *args.upstream)
    log.info("relaying %s:%s to %s:%s", *args.listen, *args.upstream)
    async with server:
        await server.serve_forever()


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    asyncio.run(_main(parse_args(argv)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
