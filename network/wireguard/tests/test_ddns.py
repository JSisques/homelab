import json
import os
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "ddns.py"

TOKEN = "ddns-token-for-the-tests"
OTHER_SECRET = "not-for-cloudflare"
ZONE_ID = "zone-1"
RECORD_ID = "record-1"
HOME_IP = "84.120.33.7"
NAME = "vpn.jsisques.net"


class FakeCloudflare:
    """The Cloudflare trace endpoint and the parts of its API the script uses."""

    def __init__(self):
        self.trace = f"fl=1\nh=1.1.1.1\nip={HOME_IP}\nts=1\n"
        self.trace_status = 200
        self.api_status = 200
        self.zones = [{"id": ZONE_ID, "name": "jsisques.net"}]
        self.records = [
            {
                "id": RECORD_ID,
                "type": "A",
                "name": NAME,
                "content": HOME_IP,
                "proxied": False,
                "ttl": 60,
            }
        ]
        self.requests = []

    def writes(self):
        return [r for r in self.requests if r["method"] not in ("GET", "HEAD")]

    def handle(self, method, path, headers, body):
        self.requests.append({"method": method, "path": path, "headers": headers, "body": body})
        url = urlsplit(path)
        query = parse_qs(url.query)
        if url.path == "/cdn-cgi/trace":
            return self.trace_status, self.trace, "text/plain"
        if not url.path.startswith("/client/v4/"):
            return 404, "", "text/plain"
        if self.api_status != 200:
            return self.api_status, self.envelope(None, success=False), "application/json"
        if headers.get("Authorization") != f"Bearer {TOKEN}":
            return 403, self.envelope(None, success=False), "application/json"
        route = url.path.removeprefix("/client/v4")
        if method == "GET" and route == "/zones":
            zones = [z for z in self.zones if z["name"] == query.get("name", [""])[0]]
            return 200, self.envelope(zones), "application/json"
        records_route = f"/zones/{ZONE_ID}/dns_records"
        if method == "GET" and route == records_route:
            records = [
                r
                for r in self.records
                if r["name"] == query.get("name", [""])[0]
                and r["type"] == query.get("type", [""])[0]
            ]
            return 200, self.envelope(records), "application/json"
        if method == "POST" and route == records_route:
            record = dict(json.loads(body), id="record-new")
            self.records.append(record)
            return 200, self.envelope(record), "application/json"
        if method == "PATCH" and route.startswith(records_route + "/"):
            record_id = route.rsplit("/", 1)[1]
            for record in self.records:
                if record["id"] == record_id:
                    record.update(json.loads(body))
                    return 200, self.envelope(record), "application/json"
        return 404, self.envelope(None, success=False), "application/json"

    @staticmethod
    def envelope(result, success=True):
        errors = [] if success else [{"code": 9109, "message": "Invalid access token"}]
        return json.dumps({"success": success, "errors": errors, "messages": [], "result": result})


@pytest.fixture
def cloudflare():
    fake = FakeCloudflare()

    class Handler(BaseHTTPRequestHandler):
        def _serve(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode() if length else ""
            status, text, content_type = fake.handle(
                self.command, self.path, dict(self.headers), body
            )
            data = text if isinstance(text, bytes) else text.encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = _serve

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    fake.url = f"http://127.0.0.1:{server.server_address[1]}"
    yield fake
    server.shutdown()
    server.server_close()


@pytest.fixture
def secrets(tmp_path):
    path = tmp_path / ".secrets"
    path.write_text(f"WIREGUARD_PRIVATE_KEY={OTHER_SECRET}\nCLOUDFLARE_DDNS_API_TOKEN={TOKEN}\n")
    return path


def textfile_dir(secrets):
    """The textfile directory of Alloy for a test, next to its secrets file."""
    directory = secrets.parent / "textfile"
    if not directory.exists():
        directory.mkdir()
    return directory


def run(cloudflare, secrets):
    env = dict(
        os.environ,
        SECRETS_FILE=str(secrets),
        CLOUDFLARE_API_URL=f"{cloudflare.url}/client/v4",
        DDNS_TRACE_URL=f"{cloudflare.url}/cdn-cgi/trace",
        TEXTFILE_DIR=str(textfile_dir(secrets)),
    )
    return subprocess.run(
        [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30
    )


def test_unchanged_ip_makes_no_write_and_logs_nothing(cloudflare, secrets):
    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    assert cloudflare.writes() == []
    assert result.stdout == ""
    assert result.stderr == ""


def test_record_set_by_hand_to_another_address_is_restored(cloudflare, secrets):
    cloudflare.records[0]["content"] = "84.120.33.9"

    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    [write] = cloudflare.writes()
    assert write["method"] == "PATCH"
    assert write["path"] == f"/client/v4/zones/{ZONE_ID}/dns_records/{RECORD_ID}"
    assert json.loads(write["body"]) == {"content": HOME_IP, "proxied": False, "ttl": 60}
    assert cloudflare.records[0]["content"] == HOME_IP
    assert f"updated {NAME} from 84.120.33.9 to {HOME_IP}" in result.stdout


def test_proxied_record_is_set_back_to_dns_only_with_a_short_ttl(cloudflare, secrets):
    cloudflare.records[0].update(proxied=True, ttl=1)

    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    [write] = cloudflare.writes()
    assert json.loads(write["body"]) == {"content": HOME_IP, "proxied": False, "ttl": 60}
    assert cloudflare.records[0]["proxied"] is False
    assert f"updated {NAME}" in result.stdout


def test_missing_record_is_created_unproxied(cloudflare, secrets):
    cloudflare.records.clear()

    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    [write] = cloudflare.writes()
    assert write["method"] == "POST"
    assert json.loads(write["body"]) == {
        "type": "A",
        "name": NAME,
        "content": HOME_IP,
        "proxied": False,
        "ttl": 60,
    }
    assert f"created {NAME} at {HOME_IP}" in result.stdout


def test_only_the_ddns_token_reaches_cloudflare(cloudflare, secrets):
    cloudflare.records[0]["content"] = "84.120.33.9"

    run(cloudflare, secrets)

    api = [r for r in cloudflare.requests if r["path"].startswith("/client/v4/")]
    assert api
    assert all(r["headers"].get("Authorization") == f"Bearer {TOKEN}" for r in api)
    assert all(OTHER_SECRET not in json.dumps(r) for r in cloudflare.requests)


def test_cloudflare_error_fails_the_run_without_writing_or_leaking_the_token(cloudflare, secrets):
    cloudflare.api_status = 403

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert cloudflare.writes() == []
    assert "wireguard-ddns:" in result.stderr
    assert "403" in result.stderr
    assert "Invalid access token" in result.stderr
    assert TOKEN not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "trace",
    ["fl=1\nts=1\n", "ip=not-an-ip\n", "ip=192.168.0.1\n", "ip=2001:db8::1\n"],
    ids=["no-ip", "garbage", "private", "ipv6"],
)
def test_unusable_public_ip_fails_before_cloudflare(cloudflare, secrets, trace):
    cloudflare.trace = trace

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert "wireguard-ddns:" in result.stderr
    assert not [r for r in cloudflare.requests if r["path"].startswith("/client/v4/")]


def test_trace_is_read_over_ipv4_only(cloudflare, secrets):
    # A trace endpoint listening on IPv6 only: a read over IPv6 would reach it
    # and get an address; the IPv4-only read cannot, so the run fails before
    # any Cloudflare call.
    reached = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            reached.append(self.path)
            data = f"ip={HOME_IP}\n".encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    class IPv6Server(ThreadingHTTPServer):
        address_family = socket.AF_INET6

    try:
        server = IPv6Server(("::1", 0), Handler)
    except OSError:
        pytest.skip("no IPv6 loopback")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = dict(
        os.environ,
        SECRETS_FILE=str(secrets),
        CLOUDFLARE_API_URL=f"{cloudflare.url}/client/v4",
        DDNS_TRACE_URL=f"http://[::1]:{server.server_address[1]}/cdn-cgi/trace",
        TEXTFILE_DIR=str(textfile_dir(secrets)),
    )
    try:
        result = subprocess.run(
            [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30
        )
    finally:
        server.shutdown()
        server.server_close()

    assert result.returncode == 1
    assert "cannot read the public IP" in result.stderr
    assert reached == []
    assert cloudflare.requests == []


def test_trace_that_is_not_utf_8_fails_with_one_line(cloudflare, secrets):
    cloudflare.trace = b"ip=\xff\xfe\n"

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert result.stderr.startswith("wireguard-ddns: ")
    assert "Traceback" not in result.stderr
    assert not [r for r in cloudflare.requests if r["path"].startswith("/client/v4/")]


def test_unreachable_trace_fails_before_cloudflare(cloudflare, secrets):
    cloudflare.trace_status = 500

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert "public IP" in result.stderr
    assert not [r for r in cloudflare.requests if r["path"].startswith("/client/v4/")]


@pytest.mark.parametrize("content", ["WIREGUARD_PRIVATE_KEY=x\n", "CLOUDFLARE_DDNS_API_TOKEN=\n"])
def test_missing_token_fails_without_any_request(cloudflare, secrets, content):
    secrets.write_text(content)

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert "CLOUDFLARE_DDNS_API_TOKEN" in result.stderr
    assert cloudflare.requests == []


def test_unreadable_secrets_file_fails_without_any_request(cloudflare, tmp_path):
    result = run(cloudflare, tmp_path / "missing")

    assert result.returncode == 1
    assert "wireguard-ddns:" in result.stderr
    assert cloudflare.requests == []


def test_token_echoed_by_an_error_never_reaches_the_log(cloudflare, secrets):
    handle = cloudflare.handle

    def echo(method, path, headers, body):
        if path.startswith("/client/v4/zones"):
            error = {"code": 6003, "message": "bad header " + headers.get("Authorization", "")}
            answer = {"success": False, "errors": [error], "result": None}
            return 400, json.dumps(answer), "application/json"
        return handle(method, path, headers, body)

    cloudflare.handle = echo

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert "bad header Bearer ***" in result.stderr
    assert TOKEN not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "body",
    ["[]", '{"success": true', b'{"success": true, "result": "\xff\xfe"}'],
    ids=["not-an-object", "cut-off", "not-utf-8"],
)
def test_malformed_api_answer_fails_with_one_line(cloudflare, secrets, body):
    handle = cloudflare.handle

    def malformed(method, path, headers, body_in):
        if path.startswith("/client/v4/"):
            return 200, body, "application/json"
        return handle(method, path, headers, body_in)

    cloudflare.handle = malformed

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert result.stderr.startswith("wireguard-ddns: ")
    assert result.stderr.count("\n") == 1
    assert "Traceback" not in result.stderr
    assert cloudflare.writes() == []


def test_token_that_is_not_plain_ascii_fails_without_any_request(cloudflare, secrets):
    secrets.write_text("CLOUDFLARE_DDNS_API_TOKEN=tokén\n")

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert "CLOUDFLARE_DDNS_API_TOKEN" in result.stderr
    assert "tokén" not in result.stderr
    assert cloudflare.requests == []


def test_settings_only_change_logs_what_changed(cloudflare, secrets):
    cloudflare.records[0].update(proxied=True, ttl=1)

    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    assert result.stdout == (
        f"wireguard-ddns: updated {NAME} at {HOME_IP}: proxied true to false, TTL 1 to 60\n"
    )


def test_two_records_with_the_name_fail_without_writing(cloudflare, secrets):
    cloudflare.records.append(dict(cloudflare.records[0], id="record-2", content="84.120.33.9"))

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert cloudflare.writes() == []
    assert "2 A records" in result.stderr


METRIC = "wireguard_ddns_last_success_timestamp_seconds"


def published(secrets):
    """The value of the metric in the textfile directory, or None."""
    path = textfile_dir(secrets) / "wireguard-ddns.prom"
    if not path.exists():
        return None
    values = [
        line.split()[1] for line in path.read_text().splitlines() if line.startswith(METRIC + " ")
    ]
    return int(values[-1]) if values else None


def test_run_with_nothing_to_write_publishes_the_last_success(cloudflare, secrets):
    before = int(time.time())

    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    assert before <= published(secrets) <= int(time.time())


def test_run_that_writes_publishes_the_last_success(cloudflare, secrets):
    cloudflare.records[0]["content"] = "84.120.33.9"
    before = int(time.time())

    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    assert cloudflare.writes()
    assert before <= published(secrets) <= int(time.time())


def test_metric_is_in_the_prometheus_text_format_and_replaced_whole(cloudflare, secrets):
    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    directory = textfile_dir(secrets)
    assert sorted(path.name for path in directory.iterdir()) == ["wireguard-ddns.prom"]
    lines = (directory / "wireguard-ddns.prom").read_text().splitlines()
    assert lines[0].startswith(f"# HELP {METRIC} ")
    assert lines[1] == f"# TYPE {METRIC} gauge"
    assert lines[2] == f"{METRIC} {published(secrets)}"
    assert len(lines) == 3


@pytest.mark.parametrize("failure", ["cloudflare", "trace", "token"])
def test_failed_run_keeps_the_previous_last_success(cloudflare, secrets, failure):
    previous = f"# TYPE {METRIC} gauge\n{METRIC} 1000\n"
    (textfile_dir(secrets) / "wireguard-ddns.prom").write_text(previous)
    if failure == "cloudflare":
        cloudflare.api_status = 403
    elif failure == "trace":
        cloudflare.trace_status = 500
    else:
        secrets.write_text("CLOUDFLARE_DDNS_API_TOKEN=\n")

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert (textfile_dir(secrets) / "wireguard-ddns.prom").read_text() == previous


def test_unwritable_metric_fails_the_run_and_keeps_the_write_in_the_log(cloudflare, secrets):
    cloudflare.records[0]["content"] = "84.120.33.9"
    directory = textfile_dir(secrets)
    directory.rmdir()
    directory.write_text("not a directory")

    result = run(cloudflare, secrets)

    assert result.returncode == 1
    assert cloudflare.records[0]["content"] == HOME_IP
    assert f"updated {NAME} from 84.120.33.9 to {HOME_IP}" in result.stdout
    assert result.stderr.startswith("wireguard-ddns: cannot write ")
    assert result.stderr.count("\n") == 1
    assert "Traceback" not in result.stderr


def test_missing_textfile_directory_fails_with_one_line(cloudflare, secrets):
    textfile_dir(secrets).rmdir()
    env = dict(
        os.environ,
        SECRETS_FILE=str(secrets),
        CLOUDFLARE_API_URL=f"{cloudflare.url}/client/v4",
        DDNS_TRACE_URL=f"{cloudflare.url}/cdn-cgi/trace",
        TEXTFILE_DIR=str(secrets.parent / "missing"),
    )

    result = subprocess.run(
        [sys.executable, str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30
    )

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.startswith("wireguard-ddns: cannot write ")
    assert result.stderr.count("\n") == 1


@pytest.mark.skipif(not hasattr(os, "umask"), reason="POSIX file modes")
def test_metric_is_readable_by_alloy_under_a_restrictive_umask(cloudflare, secrets):
    # Alloy reads the file as another user, whatever umask the run has.
    old = os.umask(0o077)
    try:
        result = run(cloudflare, secrets)
    finally:
        os.umask(old)

    assert result.returncode == 0, result.stderr
    mode = (textfile_dir(secrets) / "wireguard-ddns.prom").stat().st_mode & 0o777
    assert mode == 0o644


def test_a_leftover_temporary_file_is_replaced(cloudflare, secrets):
    directory = textfile_dir(secrets)
    (directory / ".wireguard-ddns.prom.tmp").write_text("half a file")
    (directory / "wireguard-ddns.prom").write_text(f"{METRIC} 1000\n")

    result = run(cloudflare, secrets)

    assert result.returncode == 0, result.stderr
    assert published(secrets) > 1000
    assert sorted(path.name for path in directory.iterdir()) == ["wireguard-ddns.prom"]
