import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "peers_check.py"

# Placeholders, not keys: the check compares keys as strings.
PHONE_KEY = "phone-public-key"
LAPTOP_KEY = "laptop-public-key"


def run_check(peers, tmp_path):
    path = tmp_path / "peers.json"
    path.write_text(json.dumps(peers))
    return subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)


def peer(name, public_key, address):
    return {"name": name, "public_key": public_key, "address": address}


def test_no_peers_passes(tmp_path):
    result = run_check([], tmp_path)
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_distinct_peers_pass(tmp_path):
    result = run_check(
        [peer("phone", PHONE_KEY, "10.10.0.2/32"), peer("laptop", LAPTOP_KEY, "10.10.0.3/32")],
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_two_peers_sharing_a_key_fail(tmp_path):
    result = run_check(
        [peer("phone", PHONE_KEY, "10.10.0.2/32"), peer("laptop", PHONE_KEY, "10.10.0.3/32")],
        tmp_path,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "phone and laptop share the public key" in result.stderr


@pytest.mark.parametrize("second", ["10.10.0.2/32", "10.10.0.2"])
def test_two_peers_sharing_a_tunnel_address_fail(tmp_path, second):
    result = run_check(
        [peer("phone", PHONE_KEY, "10.10.0.2/32"), peer("laptop", LAPTOP_KEY, second)],
        tmp_path,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "phone and laptop share the tunnel address 10.10.0.2/32" in result.stderr


def test_both_violations_are_reported(tmp_path):
    result = run_check(
        [peer("phone", PHONE_KEY, "10.10.0.2/32"), peer("laptop", PHONE_KEY, "10.10.0.2/32")],
        tmp_path,
    )
    assert result.returncode == 1
    assert "share the public key" in result.stderr
    assert "share the tunnel address" in result.stderr


@pytest.mark.parametrize(
    "peers",
    [
        None,
        {"phone": PHONE_KEY},
        [peer("phone", PHONE_KEY, "not-an-address")],
        [{"name": "phone", "address": "10.10.0.2/32"}],
    ],
)
def test_malformed_peers_fail_closed(tmp_path, peers):
    result = run_check(peers, tmp_path)
    assert result.returncode == 2, result.stdout + result.stderr
    assert result.stderr


def test_without_an_argument_it_prints_the_usage():
    result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 2
    assert "Usage" in result.stderr
