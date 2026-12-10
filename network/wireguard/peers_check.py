"""Check the WireGuard peers in Git: no two peers share a key or a tunnel address.

Usage: python3 network/wireguard/peers_check.py PEERS.json

PEERS.json is the peers list of the wireguard LXC in network/lxc.yaml,
converted to JSON, as the CI does:

    yq -o=json '.all.hosts.wireguard.peers' network/lxc.yaml > peers.json

Each peer is {name, public_key, address} (ADR-0083). The wireguard role
writes one [Peer] per entry, and WireGuard routes a tunnel address to one peer
only and identifies a peer by its key, so two peers sharing either would
silently take each other's traffic. The addresses are compared as networks,
so 10.10.0.2 and 10.10.0.2/32 are the same address.

Exit status: 0 when the peers pass, 1 when two peers share a key or a tunnel
address, 2 on a usage, read or format error: a list that is missing or is not
a list, a peer without its name, key or address, or an address that is not
one. The check fails closed rather than guess.
"""

import ipaddress
import json
import sys
from pathlib import Path

FIELDS = ("name", "public_key", "address")


class Malformed(Exception):
    """The peers are not a list of {name, public_key, address}."""


def read_peers(path):
    try:
        peers = json.loads(Path(path).read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise Malformed(f"cannot read {path}: {error}") from error
    if not isinstance(peers, list):
        raise Malformed(
            "the peers are not a list: network/lxc.yaml must define "
            "all.hosts.wireguard.peers, [] when there is no device"
        )
    for index, entry in enumerate(peers):
        if not isinstance(entry, dict):
            raise Malformed(f"peer {index} is not a mapping of {', '.join(FIELDS)}")
        for field in FIELDS:
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                raise Malformed(f"peer {entry.get('name', index)} has no {field}")
        try:
            ipaddress.ip_network(entry["address"].strip())
        except ValueError as error:
            raise Malformed(f"peer {entry['name']}: {error}") from error
    return peers


def violations(peers):
    """One message for each pair of peers sharing a key or a tunnel address."""
    found = []
    by_key = {}
    by_address = {}
    for entry in peers:
        name = entry["name"].strip()
        key = entry["public_key"].strip()
        address = ipaddress.ip_network(entry["address"].strip())
        if key in by_key:
            found.append(f"{by_key[key]} and {name} share the public key {key}")
        else:
            by_key[key] = name
        if address in by_address:
            found.append(f"{by_address[address]} and {name} share the tunnel address {address}")
        else:
            by_address[address] = name
    return found


def main(argv):
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        peers = read_peers(argv[1])
    except Malformed as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    found = violations(peers)
    for message in found:
        print(f"error: {message}", file=sys.stderr)
    if found:
        return 1
    print(f"OK: {len(peers)} WireGuard peer(s), no shared key or tunnel address")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
