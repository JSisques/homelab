"""Generate the key pair of a new WireGuard client and print its configuration.

Usage: python3 network/wireguard/new_client.py NAME ADDRESS
           --server-public-key KEY [--endpoint HOST:PORT]

Run it on a trusted machine, never in the CI: it prints the client's private
key. It needs `wg` (the wireguard-tools package) and `qrencode` on the PATH;
docs/operations/network.md#wireguard shows how to run it in a container.

It prints, in this order:

1. The client configuration, with the new private key: import it into the
   device, then discard it. It never enters the repository (ADR-0083).
2. The same configuration as a QR code, for the WireGuard mobile app.
3. The peer entry to add to the peers of the wireguard LXC in
   network/lxc.yaml, with the public key only. The device connects once that
   commit is deployed.

ADDRESS is the client's tunnel address, a free address from 10.10.0.2 to
10.10.0.254 (10.10.0.1 is the server). KEY is the server's public key,
`wg pubkey` of WIREGUARD_PRIVATE_KEY. The endpoint defaults to
vpn.jsisques.net:51820 (ADR-0083). The client sends only 192.168.0.0/24
through the tunnel, and uses the AdGuard Home replicas, 192.168.0.203 and
192.168.0.204, as its DNS servers (#209).

Exit status: 0 on success, 2 on a usage error or a missing tool.
"""

import argparse
import ipaddress
import shutil
import subprocess
import sys

TUNNEL = ipaddress.ip_network("10.10.0.0/24")
SERVER = ipaddress.ip_address("10.10.0.1")
DNS = "192.168.0.203, 192.168.0.204"
LAN = "192.168.0.0/24"
DEFAULT_ENDPOINT = "vpn.jsisques.net:51820"
# Keeps the NAT mapping of a phone's network open, so the tunnel survives idle
# periods behind a router or carrier NAT.
KEEPALIVE = 25


class UsageError(Exception):
    """A wrong argument or a missing tool."""


def client_address(text):
    """The client's /32 inside the tunnel, never the network, broadcast or server."""
    try:
        network = ipaddress.ip_network(text.strip(), strict=True)
    except ValueError:
        network = None
    if (
        network is None
        or network.prefixlen != 32
        or network.network_address not in TUNNEL
        or network.network_address in (TUNNEL.network_address, TUNNEL.broadcast_address, SERVER)
    ):
        raise UsageError(
            f"{text} is not a client address: use a free address from 10.10.0.2 to 10.10.0.254"
        )
    return network


def require(tool, package):
    if shutil.which(tool) is None:
        raise UsageError(f"{tool} is not on the PATH: install {package}")


def wg(*args, stdin=None):
    return subprocess.run(
        ["wg", *args], input=stdin, capture_output=True, text=True, check=True
    ).stdout.strip()


def configuration(private_key, address, server_public_key, endpoint):
    return (
        "[Interface]\n"
        f"PrivateKey = {private_key}\n"
        f"Address = {address}\n"
        f"DNS = {DNS}\n"
        "\n"
        "[Peer]\n"
        f"PublicKey = {server_public_key}\n"
        f"Endpoint = {endpoint}\n"
        f"AllowedIPs = {LAN}\n"
        f"PersistentKeepalive = {KEEPALIVE}\n"
    )


def peer_entry(name, public_key, address):
    return (
        f"        - name: {name}\n"
        f"          public_key: {public_key}\n"
        f"          address: {address}\n"
    )


def parse(argv):
    parser = argparse.ArgumentParser(
        description="Generate the key pair of a new WireGuard client and print its configuration."
    )
    parser.add_argument("name", help="the device's name in network/lxc.yaml")
    parser.add_argument("address", help="a free tunnel address from 10.10.0.2 to 10.10.0.254")
    parser.add_argument(
        "--server-public-key", required=True, help="wg pubkey of WIREGUARD_PRIVATE_KEY"
    )
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help=f"default {DEFAULT_ENDPOINT}")
    return parser.parse_args(argv)


def main(argv):
    args = parse(argv)
    try:
        address = client_address(args.address)
        require("wg", "wireguard-tools")
        require("qrencode", "qrencode")
    except UsageError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    private_key = wg("genkey")
    public_key = wg("pubkey", stdin=private_key + "\n")
    config = configuration(private_key, address, args.server_public_key.strip(), args.endpoint)
    qr = subprocess.run(
        ["qrencode", "-t", "ansiutf8"], input=config, capture_output=True, text=True, check=True
    ).stdout
    print("# The client configuration. Import it into the device, then discard it.")
    print(config)
    print("# The same configuration, for the WireGuard mobile app.")
    print(qr)
    print("# Add this entry to the peers of the wireguard LXC in network/lxc.yaml:")
    print(peer_entry(args.name, public_key, address), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
