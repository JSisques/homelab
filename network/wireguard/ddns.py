"""Keep the A record vpn.jsisques.net at the home's public IP (ADR-0083, #210).

Usage: python3 ddns.py

Installed by the wireguard role as /usr/local/sbin/wireguard-ddns and run by
wireguard-ddns.timer, as root, in the wireguard LXC. Each run:

1. Reads the home's public IPv4 address from Cloudflare's trace endpoint on
   api.cloudflare.com, the host of the API, connecting over IPv4 only, so
   the answer is never an IPv6 address. Not https://1.1.1.1: some routers
   answer that address themselves, with a certificate that does not verify.
2. Reads the A record vpn.jsisques.net from the Cloudflare API, the zone and
   the record looked up by name, so the token needs only Zone / DNS / Edit on
   the jsisques.net zone.
3. Writes only when the record differs from what it should be: the public
   IP, not proxied (WireGuard is UDP, which Cloudflare's proxy does not
   carry) and a TTL of 60 seconds. A record changed by hand is restored; a
   missing one is created. A run with nothing to change makes no write and
   prints nothing.

Every write is printed to stdout and every failure to stderr, both to the
journal, which Grafana Alloy ships to Loki. The token never reaches the
output.

After every successful run, one that wrote nothing or whose write succeeded,
the time is published as

  wireguard_ddns_last_success_timestamp_seconds

in wireguard-ddns.prom, in the textfile directory of Alloy, where the
WireGuardDdnsStale alert reads it (#211). A failed run keeps the previous
value.

The token is CLOUDFLARE_DDNS_API_TOKEN, read from the secrets of the LXC,
which platform/services.yaml writes as KEY=value lines (ADR-0034), and only
that key: not the certificates' CLOUDFLARE_DNS_API_TOKEN. The secrets file,
the API, the trace endpoint and the textfile directory can be changed
through the environment, for the tests: SECRETS_FILE, CLOUDFLARE_API_URL,
DDNS_TRACE_URL and TEXTFILE_DIR.

Exit status: 0 when the record is right or was made right and the metric is
published, 1 on a failure.
"""

import http.client
import ipaddress
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

NAME = "vpn.jsisques.net"
ZONE = "jsisques.net"
# Short, so a new public IP reaches the clients' resolvers within a minute of
# the update.
TTL = 60
TOKEN_KEY = "CLOUDFLARE_DDNS_API_TOKEN"
TIMEOUT = 30

SECRETS_FILE = os.environ.get("SECRETS_FILE", "/opt/services/.secrets")
API_URL = os.environ.get("CLOUDFLARE_API_URL", "https://api.cloudflare.com/client/v4")
TRACE_URL = os.environ.get("DDNS_TRACE_URL", "https://api.cloudflare.com/cdn-cgi/trace")
TEXTFILE_DIR = Path(os.environ.get("TEXTFILE_DIR", "/var/lib/alloy/textfile"))
METRIC = "wireguard_ddns_last_success_timestamp_seconds"
METRIC_FILE = TEXTFILE_DIR / "wireguard-ddns.prom"


class Failure(Exception):
    """A run that cannot make the record right; the message says why."""


def read_token(path):
    """The last value of TOKEN_KEY in the secrets file, never empty."""
    try:
        lines = Path(path).read_text().splitlines()
    except OSError as error:
        raise Failure(f"cannot read {path}: {error.strerror}") from None
    values = [line.split("=", 1)[1] for line in lines if line.startswith(f"{TOKEN_KEY}=")]
    token = values[-1].strip() if values else ""
    if not token:
        raise Failure(f"{TOKEN_KEY} is missing or empty in {path}")
    # A Cloudflare token is plain ASCII; anything else cannot go in a header.
    if not token.isascii() or not token.isprintable() or " " in token:
        raise Failure(f"{TOKEN_KEY} in {path} is not a Cloudflare token: not plain ASCII")
    return token


def read_trace():
    """The body of the trace endpoint, read over IPv4 only.

    Binding the local end to 0.0.0.0 makes every IPv6 address of the host
    fail, so the connection, and the address the trace reports, are IPv4.
    """
    url = urllib.parse.urlsplit(TRACE_URL)
    connection_class = (
        http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    )
    connection = connection_class(
        url.hostname, url.port, timeout=TIMEOUT, source_address=("0.0.0.0", 0)
    )
    try:
        connection.request("GET", url.path or "/")
        response = connection.getresponse()
        text = response.read().decode(errors="replace")
    finally:
        connection.close()
    if response.status != 200:
        raise OSError(f"HTTP {response.status}")
    return text


def public_ip():
    """The home's public IPv4 address, from the ip= line of the trace."""
    try:
        text = read_trace()
    except (OSError, http.client.HTTPException) as error:
        raise Failure(f"cannot read the public IP over IPv4 from {TRACE_URL}: {error}") from None
    values = [line[3:].strip() for line in text.splitlines() if line.startswith("ip=")]
    if not values:
        raise Failure(f"no public IP in the answer of {TRACE_URL}")
    try:
        address = ipaddress.ip_address(values[0])
    except ValueError:
        raise Failure(f"the public IP {values[0]!r} from {TRACE_URL} is not an address") from None
    if address.version != 4 or not address.is_global:
        raise Failure(f"the public IP {address} from {TRACE_URL} is not a public IPv4 address")
    return str(address)


class Cloudflare:
    """The few calls of the Cloudflare API this script makes."""

    def __init__(self, token):
        self._token = token

    def call(self, method, path, query=None, body=None):
        url = API_URL + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(url, data=data, method=method)
        request.add_header("Authorization", f"Bearer {self._token}")
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                status, text = response.status, response.read().decode(errors="replace")
        except urllib.error.HTTPError as error:
            status, text = error.code, error.read().decode(errors="replace")
        except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
            raise Failure(self._redact(f"{method} {path}: {error!r}")) from None
        try:
            answer = json.loads(text)
        except ValueError:
            answer = None
        if not isinstance(answer, dict):
            raise Failure(f"{method} {path}: HTTP {status}, not a Cloudflare API answer")
        if status != 200 or answer.get("success") is not True:
            errors = "; ".join(
                f"{e.get('code')} {e.get('message')}"
                for e in answer.get("errors") or []
                if isinstance(e, dict)
            )
            message = f"{method} {path}: HTTP {status}" + (f": {errors}" if errors else "")
            raise Failure(self._redact(message))
        return answer.get("result")

    def _redact(self, text):
        """The text with the token hidden, should Cloudflare ever echo it."""
        return text.replace(self._token, "***")


def update(cloudflare, address):
    """Make the record right; returns the line to log, or None if it was."""
    zones = cloudflare.call("GET", "/zones", {"name": ZONE})
    if not isinstance(zones, list) or len(zones) != 1:
        count = len(zones) if isinstance(zones, list) else "no list of"
        raise Failure(f"the token sees {count} zones named {ZONE}, not 1")
    records_path = f"/zones/{zones[0]['id']}/dns_records"
    records = cloudflare.call("GET", records_path, {"type": "A", "name": NAME})
    if not isinstance(records, list):
        raise Failure(f"GET {records_path}: no list of records in the answer")
    wanted = {"content": address, "proxied": False, "ttl": TTL}
    if not records:
        cloudflare.call("POST", records_path, body={"type": "A", "name": NAME, **wanted})
        return f"created {NAME} at {address}, not proxied, TTL {TTL}"
    if len(records) > 1:
        raise Failure(f"{ZONE} has {len(records)} A records named {NAME}, not 1: fix it by hand")
    record = records[0]
    if all(record.get(key) == value for key, value in wanted.items()):
        return None
    cloudflare.call("PATCH", f"{records_path}/{record['id']}", body=wanted)
    old = record.get("content")
    line = (
        f"updated {NAME} from {old} to {address}"
        if old != address
        else f"updated {NAME} at {address}"
    )
    settings = [
        f"{label} {json.dumps(record.get(key))} to {json.dumps(wanted[key])}"
        for key, label in (("proxied", "proxied"), ("ttl", "TTL"))
        if record.get(key) != wanted[key]
    ]
    return line + (": " + ", ".join(settings) if settings else "")


def publish_success():
    """Publish the time of this successful run for the WireGuardDdnsStale alert.

    Written to a temporary file and renamed, so Alloy never reads half a
    file; mode 0644 because Alloy reads it as another user.
    """
    temporary = TEXTFILE_DIR / ".wireguard-ddns.prom.tmp"
    text = (
        f"# HELP {METRIC} When the record vpn.jsisques.net was last checked or made right.\n"
        f"# TYPE {METRIC} gauge\n"
        f"{METRIC} {int(time.time())}\n"
    )
    try:
        temporary.write_text(text)
        temporary.chmod(0o644)
        temporary.replace(METRIC_FILE)
    except OSError as error:
        raise Failure(f"cannot write {METRIC_FILE}: {error.strerror or error}") from None


def main():
    try:
        token = read_token(SECRETS_FILE)
        line = update(Cloudflare(token), public_ip())
    except Failure as failure:
        print(f"wireguard-ddns: {failure}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, AttributeError, IndexError) as error:
        print(f"wireguard-ddns: unexpected answer from Cloudflare: {error!r}", file=sys.stderr)
        return 1
    # The write is logged even when the metric cannot be published after it.
    if line:
        print(f"wireguard-ddns: {line}", flush=True)
    try:
        publish_success()
    except Failure as failure:
        print(f"wireguard-ddns: {failure}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
