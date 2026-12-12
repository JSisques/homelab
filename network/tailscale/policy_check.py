"""Check the tailnet policy file: only the owner reaches 192.168.0.0/24.

Usage: python3 network/tailscale/policy_check.py network/tailscale/policy.json

The policy in network/tailscale/policy.json is deployed by OpenTofu to the
tailnet (ADR-0082): nothing but the owner may reach the LAN the subnet router
advertises. This check fails the CI when that stops being true. It fails when:

- a grants or acls rule whose destination can reach an address in
  192.168.0.0/24 ("*", an overlapping IP or CIDR, a hosts or ipsets alias
  resolving to one, a port suffix in an acls destination like host:port) has
  a source other than exactly ["autogroup:owner"]. An IPv6 destination that
  can map to the LAN counts too: ::/0 or any network covering a whole
  IPv4-mapped or 4via6 /96, an IPv4-mapped prefix such as
  ::ffff:192.168.0.0/120, or a 4via6 prefix of fd7a:115c:a1e0:b1a::/64 whose
  last 32 bits map into 192.168.0.0/24, whatever its site ID;
- a destination or alias it cannot resolve: a tag, group, autogroup or user
  destination, an unknown alias, an "add"/"remove" ipset directive or a
  malformed entry. The check fails closed rather than guess;
- autogroup:danger-all appears anywhere in the file;
- tagOwners["tag:subnet-router"] is not exactly ["autogroup:owner"];
- autoApprovers.routes["192.168.0.0/24"] is not exactly ["tag:subnet-router"];
- any other autoApprovers.routes key that parses as a CIDR or IP and can
  reach 192.168.0.0/24, IPv6 keys mapping to it included as for a
  destination (::/0, ::ffff:0:0/95, ::ffff:192.168.0.0/120, a 4via6 prefix of
  the LAN), is not exactly ["tag:subnet-router"], or that does not parse as a
  route at all: the check fails closed rather than guess;
- autoApprovers.exitNode is anything but absent or an empty list: ADR-0082
  allows no exit node;
- a key spelled in another case than the key the check reads, at the top
  level, in a rule or in a container it reads, or a key duplicated in
  another case: Tailscale decodes policy keys case-insensitively, so such
  keys are ambiguous;
- a key written twice in the same object, at any level of the file: JSON
  parsing keeps only the last value, and which one Tailscale keeps is not
  verified, so such a key is ambiguous too.

The file is plain JSON: a HuJSON file (comments, trailing commas) is rejected
with a clear message instead of parsed. Exit status: 0 when the policy passes,
1 on a violation, 2 on a usage, read or parse error.
"""

import ipaddress
import json
import sys
from pathlib import Path

LAN = ipaddress.ip_network("192.168.0.0/24")
MAPPED_V4 = ipaddress.ip_network("::ffff:0:0/96")
VIA_6 = ipaddress.ip_network("fd7a:115c:a1e0:b1a::/64")
OWNER = ["autogroup:owner"]
ROUTE = "192.168.0.0/24"
ROUTE_TAG = "tag:subnet-router"
DANGER_ALL = "autogroup:danger-all"


class Unresolvable(Exception):
    """A destination the check cannot resolve to addresses of the file."""


class _Object(dict):
    """A JSON object that remembers the keys written more than once in it."""

    duplicates = ()


def _object_pairs(pairs):
    """Build a JSON object, recording each key written twice in it once.

    json.loads keeps the last value of a duplicated key, so the check would
    read one value and ignore the other; which one Tailscale keeps is not
    verified, so the key is ambiguous.
    """
    obj = _Object()
    duplicates = []
    for key, value in pairs:
        if key in obj and key not in duplicates:
            duplicates.append(key)
        obj[key] = value
    obj.duplicates = duplicates
    return obj


def _check_duplicate_keys(node, path=""):
    """Violations for every object, at any level, with a key written twice."""
    violations = []
    if isinstance(node, dict):
        for key in getattr(node, "duplicates", ()):
            violations.append(
                f'{path or "the policy"}: key "{key}" appears more than once;'
                " it fails closed on ambiguous keys"
            )
        for key, value in node.items():
            violations.extend(_check_duplicate_keys(value, f"{path}.{key}" if path else key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            violations.extend(_check_duplicate_keys(value, f"{path}[{index}]"))
    return violations


def _case_conflicts(mapping, read_keys, path):
    """Violations for keys that make the mapping ambiguous to a decoder that
    folds case.

    Tailscale decodes policy keys case-insensitively, so a key spelled in
    another case than the one the check reads could hide a rule from it, and
    two keys of one mapping that differ only in case could not be told apart.
    Both fail closed.
    """
    read_by_fold = {read.casefold(): read for read in read_keys}
    first_by_fold = {}
    violations = []
    for key in mapping:
        folded = key.casefold()
        read = read_by_fold.get(folded)
        if read is not None:
            if key != read:
                violations.append(
                    f'{path}: key "{key}" is a case variant of "{read}",'
                    " which the check reads; it fails closed"
                )
            continue
        if folded in first_by_fold:
            violations.append(
                f'{path}: keys "{first_by_fold[folded]}" and "{key}" differ'
                " only in case; it fails closed on ambiguous keys"
            )
        first_by_fold[folded] = key
    return violations


def _valid_ports(ports):
    """True when the ports of an acls destination are "*", a single port, a
    comma list or ranges: the forms the policy syntax allows."""
    if ports == "*":
        return True
    if not ports:
        return False
    for part in ports.split(","):
        low, separator, high = part.partition("-")
        if not low.isdigit() or (separator and not high.isdigit()):
            return False
    return True


def _networks(text):
    """The networks of an IP address or CIDR, or None when it is not one."""
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    try:
        return [ipaddress.ip_network(text, strict=False)]
    except ValueError:
        return None


def _alias_values(section, names, policy):
    """The value of the first of `names` defined in `hosts` or `ipsets`."""
    mapping = policy.get(section)
    if not isinstance(mapping, dict):
        return None
    for name in names:
        if name in mapping:
            return mapping[name]
    return None


def _hosts_networks(name, policy):
    """The networks of a hosts alias, failing closed when it is not one."""
    value = _alias_values("hosts", [name, f"host:{name}"], policy)
    if value is None:
        raise Unresolvable
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        raise Unresolvable
    networks = []
    for item in value:
        item_networks = _networks(item) if isinstance(item, str) else None
        if item_networks is None:
            raise Unresolvable
        networks.extend(item_networks)
    return networks


def _ipset_networks(name, policy, seen):
    """The networks of an ipset, following its references, failing closed."""
    value = _alias_values("ipsets", [name, f"ipset:{name}"], policy)
    if value is None:
        raise Unresolvable
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        raise Unresolvable
    networks = []
    for item in value:
        if not isinstance(item, str):
            raise Unresolvable
        if item.startswith("ipset:"):
            reference = item.partition(":")[2]
            if reference in seen:
                raise Unresolvable
            networks.extend(_ipset_networks(reference, policy, seen | {reference}))
        else:
            # An "add ..." or "remove ..." composition directive, or anything
            # else that is not an address: the check cannot prove what it does.
            item_networks = _networks(item)
            if item_networks is None:
                raise Unresolvable
            networks.extend(item_networks)
    return networks


def _strip_ports(entry):
    """Split an acls destination `<host>:<ports>` into its host part.

    The ports go after the last colon; an IPv6 host is in brackets. Fails
    closed when the ports are not a valid list.
    """
    host, _, ports = entry.rpartition(":")
    if not host or not _valid_ports(ports):
        raise Unresolvable
    return host


def _resolve(entry, policy, allow_ports):
    """The networks a destination entry can reach.

    Returns None for "*", meaning every destination. Raises Unresolvable when
    the check cannot resolve the entry to addresses of the file.
    """
    if entry in ("*", "*:*"):
        return None
    if entry.startswith(("tag:", "group:", "autogroup:")):
        # They select users or devices, not addresses of the file: what they
        # reach cannot be proven from the policy, so the check fails closed.
        raise Unresolvable
    if entry.startswith("ipset:"):
        name = entry.partition(":")[2]
        if ":" in name:
            if not allow_ports:
                raise Unresolvable  # A port suffix is invalid in a grant.
            name = _strip_ports(name)
        return _ipset_networks(name, policy, set())
    if entry.startswith("host:"):
        name = entry.partition(":")[2]
        if ":" in name:
            if not allow_ports:
                raise Unresolvable  # A port suffix is invalid in a grant.
            name = _strip_ports(name)
        return _hosts_networks(name, policy)
    if allow_ports and ":" in entry:
        # An acls destination `<host>:<ports>`. An address parses first, so
        # an IPv6 without a port is not split at its colons.
        networks = _networks(entry)
        if networks is not None:
            return networks
        return _resolve(_strip_ports(entry), policy, allow_ports=False)
    networks = _networks(entry)
    if networks is not None:
        return networks
    return _hosts_networks(entry, policy)


def _maps_to_lan(network):
    """True when a destination or an auto-approved route can reach the LAN,
    IPv6 included.

    An IPv6 network reaches it through the two prefixes that embed an IPv4
    address in their last 32 bits: IPv4-mapped (::ffff:0:0/96) and 4via6
    (fd7a:115c:a1e0:b1a::/64, a 16-bit site ID then the IPv4 address). A
    network covering a whole /96 of either, such as ::/0, reaches every IPv4
    address; a narrower one reaches the IPv4 range its last 32 bits map.
    """
    if network.version == 4:
        return network.overlaps(LAN)
    for prefix in (MAPPED_V4, VIA_6):
        if not network.overlaps(prefix):
            continue
        if network.prefixlen < 96:
            return True
        low_bits = int(network.network_address) & 0xFFFFFFFF
        if ipaddress.ip_network((low_bits, network.prefixlen - 96)).overlaps(LAN):
            return True
    return False


def _destination_reaches_lan(networks):
    """True when a resolved grants or acls destination reaches the LAN: "*",
    or a network that can map to it."""
    return networks is None or any(_maps_to_lan(net) for net in networks)


def _check_rule(section, index, rule, policy):
    """The violations of one grants or acls rule."""
    label = f"{section}[{index}]"
    if not isinstance(rule, dict):
        return [f"{label}: the rule must be an object"]
    violations = _case_conflicts(rule, ("src", "dst"), label)
    destination = rule.get("dst")
    if not isinstance(destination, list):
        violations.append(f'{label}: "dst" is missing or not a list')
        return violations
    unresolvable = []
    reaching = None
    for entry in destination:
        if not isinstance(entry, str):
            violations.append(f"{label}: a destination must be a string, got {entry!r}")
            continue
        try:
            networks = _resolve(entry, policy, allow_ports=section == "acls")
        except Unresolvable:
            unresolvable.append(entry)
            continue
        if reaching is None and _destination_reaches_lan(networks):
            reaching = entry
    for entry in unresolvable:
        violations.append(
            f'{label}: destination "{entry}" cannot be resolved; the check fails closed'
        )
    if reaching is not None and rule.get("src") != OWNER:
        source = json.dumps(rule["src"]) if "src" in rule else "missing"
        violations.append(
            f'{label}: destination "{reaching}" reaches {LAN}, but src is {source},'
            ' not exactly ["autogroup:owner"]'
        )
    return violations


def _walk_strings(node, path=""):
    """Yield (path, string) for every string of the policy, with its path."""
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _walk_strings(value, f"{path}.{key}" if path else str(key))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk_strings(value, f"{path}[{index}]")


def _check_danger_all(policy):
    return [
        f"{DANGER_ALL} appears at {path}"
        for path, value in _walk_strings(policy)
        if value == DANGER_ALL
    ]


def _check_tag_owners(policy):
    tag_owners = policy.get("tagOwners")
    if not isinstance(tag_owners, dict):
        return [
            "tagOwners is missing or not an object;"
            ' tagOwners["tag:subnet-router"] must be exactly ["autogroup:owner"]'
        ]
    violations = _case_conflicts(tag_owners, (ROUTE_TAG,), "tagOwners")
    owners = tag_owners.get(ROUTE_TAG)
    if owners != OWNER:
        got = "missing" if owners is None else json.dumps(owners)
        violations.append(f'tagOwners["{ROUTE_TAG}"] is {got}, not exactly ["autogroup:owner"]')
    return violations


def _check_auto_approvers(policy):
    auto_approvers = policy.get("autoApprovers")
    if not isinstance(auto_approvers, dict):
        return [
            "autoApprovers.routes is missing or not an object;"
            ' autoApprovers.routes["192.168.0.0/24"] must be exactly ["tag:subnet-router"]'
        ]
    violations = _case_conflicts(auto_approvers, ("routes", "exitNode"), "autoApprovers")
    # ADR-0082 allows no exit node: the key must be absent or [], so anything
    # else it holds approves one and fails the check.
    if "exitNode" in auto_approvers and auto_approvers["exitNode"] != []:
        violations.append(
            f"autoApprovers.exitNode is {json.dumps(auto_approvers['exitNode'])},"
            " not absent or [] (no exit node, ADR-0082)"
        )
    routes = auto_approvers.get("routes")
    if not isinstance(routes, dict):
        violations.append(
            "autoApprovers.routes is missing or not an object;"
            ' autoApprovers.routes["192.168.0.0/24"] must be exactly ["tag:subnet-router"]'
        )
        return violations
    violations.extend(_case_conflicts(routes, (ROUTE,), "autoApprovers.routes"))
    approvers = routes.get(ROUTE)
    if approvers != [ROUTE_TAG]:
        got = "missing" if approvers is None else json.dumps(approvers)
        violations.append(
            f'autoApprovers.routes["{ROUTE}"] is {got}, not exactly ["tag:subnet-router"]'
        )
    for key, value in routes.items():
        if key == ROUTE:
            continue
        networks = _networks(key)
        if networks is None:
            # Whether the key overlaps the LAN cannot be decided from it, so
            # the check fails closed on it.
            violations.append(f'autoApprovers.routes["{key}"] is not a valid route')
        elif any(_maps_to_lan(net) for net in networks) and value != [ROUTE_TAG]:
            violations.append(
                f'autoApprovers.routes["{key}"] overlaps {LAN} and is'
                f' {json.dumps(value)}, not exactly ["tag:subnet-router"]'
            )
    return violations


def check(policy):
    """The violations of the policy: an empty list when it passes."""
    violations = _check_duplicate_keys(policy)
    violations += _case_conflicts(
        policy,
        ("grants", "acls", "tagOwners", "autoApprovers", "hosts", "ipsets"),
        "the policy",
    )
    for section in ("hosts", "ipsets"):
        mapping = policy.get(section)
        if isinstance(mapping, dict):
            violations.extend(_case_conflicts(mapping, (), section))
    for section in ("grants", "acls"):
        rules = policy.get(section, [])
        if not isinstance(rules, list):
            violations.append(f"{section}: must be a list of rules")
            continue
        for index, rule in enumerate(rules):
            violations.extend(_check_rule(section, index, rule, policy))
    violations.extend(_check_danger_all(policy))
    violations.extend(_check_tag_owners(policy))
    violations.extend(_check_auto_approvers(policy))
    return violations


def main(argv):
    if len(argv) != 2:
        print("usage: policy_check.py <policy.json>", file=sys.stderr)
        return 2
    path = Path(argv[1])
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        print(f"cannot read {path}: {error}", file=sys.stderr)
        return 2
    try:
        policy = json.loads(text, object_pairs_hook=_object_pairs)
    except json.JSONDecodeError as error:
        print(
            f"{path}: not valid JSON (plain JSON only; HuJSON with comments or"
            f" trailing commas is not accepted): {error}",
            file=sys.stderr,
        )
        return 2
    if not isinstance(policy, dict):
        print(f"{path}: the policy file must be a JSON object", file=sys.stderr)
        return 2
    violations = check(policy)
    for violation in violations:
        print(violation, file=sys.stderr)
    if violations:
        return 1
    print(f"{path}: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
