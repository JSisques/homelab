"""The denials in Squid's access log (ADR-0061).

Squid writes the log in its native format, one request per line:

    1764590000.123      0 192.168.0.207 TCP_DENIED/403 3896 CONNECT example.com:443 - ...
    time              elapsed client      code/status   bytes method host:port

A client sends `CONNECT <host>:443`, and the host is whatever the client wrote,
so it is checked to be a plain host name before it reaches a Telegram message
or the temporary allowlist.
"""

import os
import re
from collections.abc import Mapping
from pathlib import Path

# Lowercase labels of letters, digits and inner hyphens, and a top-level
# domain of letters only, so an IP address never matches. Squid's dstdomain
# compares names case-insensitively.
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_HOST = re.compile(rf"(?:{_LABEL}\.)+[a-z]{{2,63}}")
_MAX_HOST = 253


def parse_denial(line: str, clients: Mapping[str, str]) -> tuple[str, str] | None:
    """The client and the domain of a denied `CONNECT <domain>:443`, or None.

    `clients` maps the address of each client watched to its name.

    Anything else is None: an allowed request, another method or port, an IP
    address, a client that may not use the proxy at all, or a malformed line.
    """
    fields = line.split()
    if len(fields) < 7:
        return None
    client, code, method, target = fields[2], fields[3], fields[5], fields[6]
    if client not in clients or not code.startswith("TCP_DENIED/") or method != "CONNECT":
        return None
    host, _, port = target.rpartition(":")
    # ASCII first: lowercasing some Unicode letters gives ASCII ones.
    if port != "443" or not host.isascii():
        return None
    host = host.lower()
    if len(host) > _MAX_HOST or not _HOST.fullmatch(host):
        return None
    return clients[client], host


class AccessLog:
    """Reads the lines appended to the log since the last read.

    Starts at the end of the file, so denials from before the bot started are
    not sent again. The file is opened on every read, so a log rotated by
    logrotate, or truncated, is read from the start of the new file.
    """

    def __init__(self, path: Path):
        self._path = path
        self._buffer = b""
        try:
            stat = path.stat()
            self._identity, self._position = (stat.st_dev, stat.st_ino), stat.st_size
        except FileNotFoundError:
            self._identity, self._position = None, 0

    def read_lines(self) -> list[str]:
        try:
            with self._path.open("rb") as f:
                stat = os.fstat(f.fileno())
                identity = (stat.st_dev, stat.st_ino)
                if identity != self._identity or stat.st_size < self._position:
                    self._identity, self._position, self._buffer = identity, 0, b""
                f.seek(self._position)
                data = f.read()
        except FileNotFoundError:
            return []
        self._position += len(data)
        *lines, self._buffer = (self._buffer + data).split(b"\n")
        return [line.decode(errors="replace") for line in lines]
