import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "new_client.py"

CLIENT_PRIVATE = "cPrivCPrivCPrivCPrivCPrivCPrivCPrivCPrivCPo="
CLIENT_PUBLIC = "cPubCPubCPubCPubCPubCPubCPubCPubCPubCPubCPo="
SERVER_PUBLIC = "sPubSPubSPubSPubSPubSPubSPubSPubSPubSPubSPo="

# Stand-ins for wg and qrencode: wg genkey prints a fixed private key, wg
# pubkey prints the public key of that private key only, and qrencode echoes
# what it encodes behind a marker, so the tests see the QR's content. The PATH
# of the script holds only these two, so they use shell builtins only.
FAKE_WG = f"""#!/bin/sh
case "$1" in
genkey) echo {CLIENT_PRIVATE} ;;
pubkey) read key; [ "$key" = {CLIENT_PRIVATE} ] && echo {CLIENT_PUBLIC} || exit 1 ;;
*) exit 1 ;;
esac
"""
FAKE_QRENCODE = """#!/bin/sh
echo "QR($*)"
while IFS= read -r line; do echo "$line"; done
echo "END QR"
"""


@pytest.fixture
def tools(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("wg", FAKE_WG), ("qrencode", FAKE_QRENCODE)):
        path = bin_dir / name
        path.write_text(body)
        path.chmod(0o755)
    return bin_dir


def run(args, path):
    env = {**os.environ, "PATH": str(path)}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env
    )


def test_it_prints_the_client_configuration(tools):
    result = run(["phone", "10.10.0.2", "--server-public-key", SERVER_PUBLIC], tools)
    assert result.returncode == 0, result.stderr
    config = (
        "[Interface]\n"
        f"PrivateKey = {CLIENT_PRIVATE}\n"
        "Address = 10.10.0.2/32\n"
        "DNS = 192.168.0.203, 192.168.0.204\n"
        "\n"
        "[Peer]\n"
        f"PublicKey = {SERVER_PUBLIC}\n"
        "Endpoint = vpn.jsisques.net:51820\n"
        "AllowedIPs = 192.168.0.0/24\n"
        "PersistentKeepalive = 25\n"
    )
    assert config in result.stdout


def test_the_qr_code_encodes_the_same_configuration(tools):
    result = run(["phone", "10.10.0.2/32", "--server-public-key", SERVER_PUBLIC], tools)
    assert result.returncode == 0, result.stderr
    qr = result.stdout.split("QR(-t ansiutf8)\n", 1)[1].split("END QR", 1)[0]
    assert qr.startswith("[Interface]\n")
    assert f"PrivateKey = {CLIENT_PRIVATE}" in qr
    assert f"PublicKey = {SERVER_PUBLIC}" in qr


def test_it_prints_the_entry_to_commit_without_the_private_key(tools):
    result = run(["phone", "10.10.0.2", "--server-public-key", SERVER_PUBLIC], tools)
    entry = result.stdout.split("network/lxc.yaml", 1)[1]
    assert (
        "        - name: phone\n"
        f"          public_key: {CLIENT_PUBLIC}\n"
        "          address: 10.10.0.2/32\n"
    ) in entry
    assert CLIENT_PRIVATE not in entry


def test_another_endpoint_can_be_given(tools):
    result = run(
        [
            "phone",
            "10.10.0.2",
            "--server-public-key",
            SERVER_PUBLIC,
            "--endpoint",
            "203.0.113.7:51820",
        ],
        tools,
    )
    assert result.returncode == 0, result.stderr
    assert "Endpoint = 203.0.113.7:51820\n" in result.stdout


@pytest.mark.parametrize(
    "address",
    ["10.10.0.1", "10.10.0.0", "10.10.0.255", "10.10.1.2", "192.168.0.50", "10.10.0.0/24", "x"],
)
def test_an_address_that_is_not_a_free_client_address_fails(tools, address):
    result = run(["phone", address, "--server-public-key", SERVER_PUBLIC], tools)
    assert result.returncode == 2
    assert "10.10.0.2 to 10.10.0.254" in result.stderr
    assert CLIENT_PRIVATE not in result.stdout


def test_without_wg_it_fails_with_a_clear_message(tmp_path):
    result = run(["phone", "10.10.0.2", "--server-public-key", SERVER_PUBLIC], tmp_path)
    assert result.returncode == 2
    assert "wg" in result.stderr
    assert "wireguard-tools" in result.stderr


def test_the_server_public_key_is_required(tools):
    result = run(["phone", "10.10.0.2"], tools)
    assert result.returncode == 2
    assert "--server-public-key" in result.stderr
