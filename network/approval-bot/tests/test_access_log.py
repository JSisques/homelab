import pytest

from approval_bot.access_log import AccessLog, parse_denial

SMITH = "192.168.0.207"
HERMES = "192.168.0.212"
CLIENTS = {SMITH: "smith", HERMES: "hermes"}


def line(client=SMITH, code="TCP_DENIED/403", method="CONNECT", url="example.com:443"):
    return f"1764590000.123      0 {client} {code} 3896 {method} {url} - HIER_NONE/- text/html"


def test_a_denied_connect_from_a_client_gives_the_client_and_its_domain():
    assert parse_denial(line(), CLIENTS) == ("smith", "example.com")
    assert parse_denial(line(client=HERMES), CLIENTS) == ("hermes", "example.com")


def test_the_domain_is_lowercased():
    assert parse_denial(line(url="Registry.PyPI.org:443"), CLIENTS) == (
        "smith",
        "registry.pypi.org",
    )


@pytest.mark.parametrize(
    "text",
    [
        # Allowed, not denied.
        line(code="TCP_TUNNEL/200"),
        # From an address that may not use the proxy: approving would not help it.
        line(client="192.168.0.50"),
        # Only CONNECT to port 443 can ever be allowed (ADR-0061).
        line(method="GET", url="http://example.com/"),
        line(url="example.com:80"),
        line(url="example.com"),
        # An IP address is never an entry (dstdomain -n).
        line(url="140.82.121.6:443"),
        line(url="[2001:db8::1]:443"),
        # Not a host name: nothing that could break or widen the list file.
        line(url="api.github.com@example.com:443"),
        line(url="*.example.com:443"),
        line(url=".example.com:443"),
        line(url="exa_mple.com:443"),
        line(url="-example.com:443"),
        line(url="localhost:443"),
        line(url="a" * 64 + ".com:443"),
        line(url=("a" * 63 + ".") * 4 + "com:443"),
        line(url="example.com.:443"),
        line(url="example.com:443:443"),
        line(url="example.com/x:443"),
        # Lowercased, the Kelvin sign would become an ASCII k.
        line(url="example.coK:443"),
        # Not a log line.
        "",
        "garbage",
        "1764590000.123 0 192.168.0.207 TCP_DENIED/403",
    ],
)
def test_anything_else_gives_no_domain(text):
    assert parse_denial(text, CLIENTS) is None


def test_reads_only_lines_written_after_it_started(tmp_path):
    path = tmp_path / "access.log"
    path.write_text(line(url="old.example:443") + "\n")
    log = AccessLog(path)
    assert log.read_lines() == []

    with path.open("a") as f:
        f.write(line(url="new.example:443") + "\n")
    assert log.read_lines() == [line(url="new.example:443")]
    assert log.read_lines() == []


def test_keeps_a_partial_line_until_it_is_complete(tmp_path):
    path = tmp_path / "access.log"
    path.write_text("")
    log = AccessLog(path)
    with path.open("a") as f:
        f.write("first half")
    assert log.read_lines() == []
    with path.open("a") as f:
        f.write(" second half\n")
    assert log.read_lines() == ["first half second half"]


def test_reads_a_rotated_log_from_its_start(tmp_path):
    path = tmp_path / "access.log"
    path.write_text(line(url="before.example:443") + "\n")
    log = AccessLog(path)
    # logrotate moves the file away, and Squid opens a new one.
    path.rename(tmp_path / "access.log.1")
    path.write_text(line(url="after.example:443") + "\n")
    assert log.read_lines() == [line(url="after.example:443")]


def test_reads_a_truncated_log_from_its_start(tmp_path):
    path = tmp_path / "access.log"
    path.write_text(line(url="a-long-line-before.example:443") + "\n")
    log = AccessLog(path)
    path.write_text("short\n")
    assert log.read_lines() == ["short"]


def test_a_missing_log_gives_no_lines_until_it_appears(tmp_path):
    path = tmp_path / "access.log"
    log = AccessLog(path)
    assert log.read_lines() == []
    path.write_text(line() + "\n")
    assert log.read_lines() == [line()]
