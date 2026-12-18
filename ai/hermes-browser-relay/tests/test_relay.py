import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[1] / "hermes-browser-relay.py"
_spec = importlib.util.spec_from_file_location("relay", _PATH)
relay = importlib.util.module_from_spec(_spec)
sys.modules["relay"] = relay
_spec.loader.exec_module(relay)


async def _upstream(handler):
    """A server on a free local port, standing in for the egress proxy."""
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def _relay(upstream_port):
    server = await relay.serve("127.0.0.1", 0, "127.0.0.1", upstream_port)
    return server, server.sockets[0].getsockname()[1]


def test_bytes_go_both_ways_unchanged():
    async def run():
        async def echo_upper(reader, writer):
            while data := await reader.read(65536):
                writer.write(data.upper())
                await writer.drain()
            writer.close()

        upstream, upstream_port = await _upstream(echo_upper)
        server, port = await _relay(upstream_port)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        request = b"CONNECT example.com:443 HTTP/1.1\r\n\r\n"
        writer.write(request)
        await writer.drain()
        assert await reader.readexactly(len(request)) == request.upper()
        payload = bytes(range(256)) * 4096

        async def send():
            writer.write(payload)
            await writer.drain()

        # Sent and read at once: the echo fills the buffers back otherwise.
        _, echoed = await asyncio.wait_for(
            asyncio.gather(send(), reader.readexactly(len(payload))), 10
        )
        assert echoed == payload.upper()
        writer.close()
        server.close()
        upstream.close()

    asyncio.run(run())


def test_the_upstream_closing_closes_the_client():
    async def run():
        async def answer_and_close(reader, writer):
            await reader.read(100)
            writer.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            await writer.drain()
            writer.close()

        upstream, upstream_port = await _upstream(answer_and_close)
        server, port = await _relay(upstream_port)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"CONNECT example.com:443 HTTP/1.1\r\n\r\n")
        await writer.drain()
        assert await asyncio.wait_for(reader.read(), 5) == b"HTTP/1.1 403 Forbidden\r\n\r\n"
        writer.close()
        server.close()
        upstream.close()

    asyncio.run(run())


def test_the_client_closing_closes_the_upstream():
    async def run():
        closed = asyncio.Event()

        async def wait_for_eof(reader, writer):
            await reader.read()
            closed.set()
            writer.close()

        upstream, upstream_port = await _upstream(wait_for_eof)
        server, port = await _relay(upstream_port)
        _, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"hello")
        await writer.drain()
        writer.close()
        await asyncio.wait_for(closed.wait(), 5)
        server.close()
        upstream.close()

    asyncio.run(run())


def test_an_unreachable_upstream_closes_the_client():
    async def run():
        # A port nothing listens on: the relay cannot connect.
        unused, unused_port = await _upstream(lambda r, w: None)
        unused.close()
        await unused.wait_closed()
        server, port = await _relay(unused_port)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        assert await asyncio.wait_for(reader.read(), 5) == b""
        writer.close()
        server.close()

    asyncio.run(run())


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--listen", "0.0.0.0:3128"],
        ["--upstream", "192.168.0.206:3130"],
        ["--listen", "0.0.0.0", "--upstream", "192.168.0.206:3130"],
        ["--listen", "0.0.0.0:3128", "--upstream", "192.168.0.206:http"],
    ],
)
def test_both_addresses_with_their_ports_are_required(argv):
    with pytest.raises(SystemExit):
        relay.parse_args(argv)


def test_the_addresses_are_read():
    args = relay.parse_args(["--listen", "0.0.0.0:3128", "--upstream", "192.168.0.206:3130"])
    assert args.listen == ("0.0.0.0", 3128)
    assert args.upstream == ("192.168.0.206", 3130)
