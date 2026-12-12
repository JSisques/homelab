import json
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT / "policy_check.py"
REAL_POLICY = PROJECT / "policy.json"
FIXTURES = Path(__file__).parent / "fixtures"


def run_check(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


def test_the_real_policy_passes():
    result = run_check(REAL_POLICY)
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_a_destination_outside_the_lan_from_anyone_passes():
    result = run_check(FIXTURES / "non-lan-dst.json")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "destination",
    [
        "2001:db8::/32",
        "::ffff:10.0.0.0/104",
        # 4via6 site 7, 10.0.0.0/8: a 4via6 prefix of another IPv4 range.
        "fd7a:115c:a1e0:b1a:0:7:a00:0/104",
    ],
)
def test_an_ipv6_destination_that_does_not_map_to_the_lan_passes(tmp_path, destination):
    policy = {
        "tagOwners": {"tag:subnet-router": ["autogroup:owner"]},
        "autoApprovers": {"routes": {"192.168.0.0/24": ["tag:subnet-router"]}},
        "grants": [{"src": ["autogroup:member"], "dst": [destination], "ip": ["*"]}],
    }
    path = tmp_path / "p.json"
    path.write_text(json.dumps(policy))
    result = run_check(path)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("destination", "fails"),
    [
        ("fd00::/8", True),
        ("::/64", True),
        ("fd7a:115c:a1e0:b1a::/72", True),
        ("fd7a:115c:a1e0:b1a:0:7::/96", True),
        ("fd7a:115c:a1e0:b1a:0:7:8000:0/97", True),
        ("fd7a:115c:a1e0:b1a:0:7::/97", False),
        ("::ffff:128.0.0.0/97", True),
        ("::ffff:0:0/97", False),
        ("[::ffff:192.168.0.7]", True),
        # IPv4-compatible, not mapped by Tailscale.
        ("::/96", False),
        # Next to the 4via6 /64, not in it.
        ("fd7a:115c:a1e0:b1b::/64", False),
    ],
)
def test_ipv6_boundaries_of_the_lan_mapping(tmp_path, destination, fails):
    policy = {
        "tagOwners": {"tag:subnet-router": ["autogroup:owner"]},
        "autoApprovers": {"routes": {"192.168.0.0/24": ["tag:subnet-router"]}},
        "grants": [{"src": ["autogroup:member"], "dst": [destination], "ip": ["*"]}],
    }
    path = tmp_path / "p.json"
    path.write_text(json.dumps(policy))
    result = run_check(path)
    assert (result.returncode != 0) is fails, result.stdout + result.stderr


@pytest.mark.parametrize(
    "destination",
    ["::/0:*", "[::ffff:192.168.0.1]:22", "fd7a:115c:a1e0:b1a:0:7:c0a8:0/120:80,443"],
)
def test_an_acls_ipv6_destination_with_ports_reaching_the_lan_fails(tmp_path, destination):
    policy = {
        "tagOwners": {"tag:subnet-router": ["autogroup:owner"]},
        "autoApprovers": {"routes": {"192.168.0.0/24": ["tag:subnet-router"]}},
        "acls": [{"action": "accept", "src": ["autogroup:member"], "dst": [destination]}],
    }
    path = tmp_path / "p.json"
    path.write_text(json.dumps(policy))
    result = run_check(path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "reaches 192.168.0.0/24" in result.stderr


@pytest.mark.parametrize(
    ("fixture", "destination"),
    [
        ("lan-wildcard.json", "*"),
        ("lan-ip.json", "192.168.0.50"),
        ("lan-cidr.json", "192.168.0.128/25"),
        ("lan-hosts-alias.json", "lan"),
        ("lan-ipset.json", "ipset:lan"),
        ("lan-acls-port.json", "192.168.0.0/24:80,443"),
        # IPv6 forms that can map to the LAN (#256).
        ("lan-ipv6-any.json", "::/0"),
        ("lan-ipv4-mapped.json", "::ffff:192.168.0.0/120"),
        ("lan-4via6.json", "fd7a:115c:a1e0:b1a:0:7:c0a8:0/120"),
    ],
)
def test_a_rule_reaching_the_lan_from_anyone_but_the_owner_fails(fixture, destination):
    result = run_check(FIXTURES / fixture)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f'"{destination}"' in result.stderr
    assert "reaches 192.168.0.0/24" in result.stderr
    assert 'not exactly ["autogroup:owner"]' in result.stderr


@pytest.mark.parametrize(
    ("fixture", "destination"),
    [
        # The source is the owner: an unresolvable destination fails closed
        # whatever the source is.
        ("unresolvable-tag.json", "tag:server"),
        ("unresolvable-alias.json", "lan"),
    ],
)
def test_a_destination_that_cannot_be_resolved_fails_closed(fixture, destination):
    result = run_check(FIXTURES / fixture)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f'"{destination}"' in result.stderr
    assert "cannot be resolved" in result.stderr


def test_danger_all_anywhere_fails():
    result = run_check(FIXTURES / "danger-all.json")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "autogroup:danger-all appears at grants[0].src[0]" in result.stderr


def test_tag_owners_other_than_the_owner_fails():
    result = run_check(FIXTURES / "tag-owners.json")
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'tagOwners["tag:subnet-router"]' in result.stderr
    assert 'not exactly ["autogroup:owner"]' in result.stderr


def test_auto_approvers_other_than_the_tag_fails():
    result = run_check(FIXTURES / "auto-approvers.json")
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'autoApprovers.routes["192.168.0.0/24"]' in result.stderr
    assert 'not exactly ["tag:subnet-router"]' in result.stderr


@pytest.mark.parametrize(
    ("fixture", "route", "value"),
    [
        ("auto-approvers-subroute-tag.json", "192.168.0.0/25", '["tag:other"]'),
        ("auto-approvers-subroute-group.json", "192.168.0.0/25", '["group:family"]'),
        ("auto-approvers-supernet.json", "192.168.0.0/16", '["tag:other"]'),
        # IPv6 keys that can map to the LAN (#268).
        ("auto-approvers-ipv6-any.json", "::/0", '["tag:other"]'),
        ("auto-approvers-ipv4-mapped-supernet.json", "::ffff:0:0/95", '["tag:other"]'),
        ("auto-approvers-4via6.json", "fd7a:115c:a1e0:b1a:0:7:c0a8:0/120", '["tag:other"]'),
    ],
)
def test_an_overlapping_route_auto_approved_for_anyone_but_the_tag_fails(fixture, route, value):
    result = run_check(FIXTURES / fixture)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f'autoApprovers.routes["{route}"]' in result.stderr
    assert f"overlaps 192.168.0.0/24 and is {value}" in result.stderr
    assert 'not exactly ["tag:subnet-router"]' in result.stderr


def test_an_ipv4_mapped_route_key_for_anyone_but_the_tag_fails():
    # A2: an IPv4-mapped IPv6 key is the IPv4 range it maps, so it overlaps
    # the LAN like the IPv4 key does.
    result = run_check(FIXTURES / "auto-approvers-ipv4-mapped.json")
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'autoApprovers.routes["::ffff:192.168.0.0/120"] overlaps 192.168.0.0/24' in result.stderr
    assert 'not exactly ["tag:subnet-router"]' in result.stderr


@pytest.mark.parametrize(
    "key",
    [
        "192.168.0.5/32",
        "192.168.0.5",
        "[192.168.0.0/25]",
        "192.168.0.5/24",
        "192.168.1.0/23",
        "0.0.0.0/0",
        "::ffff:192.168.0.5",
    ],
)
def test_any_lan_overlapping_key_form_for_another_tag_fails(tmp_path, key):
    policy = {
        "tagOwners": {"tag:subnet-router": ["autogroup:owner"]},
        "autoApprovers": {"routes": {"192.168.0.0/24": ["tag:subnet-router"], key: ["tag:other"]}},
        "grants": [{"src": ["autogroup:owner"], "dst": ["192.168.0.0/24"], "ip": ["*"]}],
    }
    path = tmp_path / "p.json"
    path.write_text(json.dumps(policy))
    result = run_check(path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert f'autoApprovers.routes["{key}"] overlaps 192.168.0.0/24' in result.stderr


@pytest.mark.parametrize(
    "value",
    [
        "tag:subnet-router",
        ["tag:subnet-router", "tag:subnet-router"],
        ["tag:other", "tag:subnet-router"],
        [],
        None,
    ],
)
def test_a_lan_subroute_value_other_than_exactly_the_tag_fails(tmp_path, value):
    policy = {
        "tagOwners": {"tag:subnet-router": ["autogroup:owner"]},
        "autoApprovers": {
            "routes": {"192.168.0.0/24": ["tag:subnet-router"], "192.168.0.0/25": value}
        },
        "grants": [{"src": ["autogroup:owner"], "dst": ["192.168.0.0/24"], "ip": ["*"]}],
    }
    path = tmp_path / "p.json"
    path.write_text(json.dumps(policy))
    assert run_check(path).returncode == 1


def test_an_auto_approved_route_key_that_is_not_a_route_fails_closed():
    # The approver is the correct tag: the key itself is what fails the check.
    result = run_check(FIXTURES / "auto-approvers-invalid-route.json")
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'autoApprovers.routes["not-a-route"] is not a valid route' in result.stderr


def test_lan_subroutes_for_the_tag_and_non_overlapping_keys_pass():
    # A LAN subroute for exactly the tag passes; a non-overlapping IPv4 key
    # for another tag and an IPv6 key outside the IPv4-mapped and 4via6
    # prefixes pass too.
    result = run_check(FIXTURES / "auto-approvers-pass.json")
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


@pytest.mark.parametrize(
    ("fixture", "value"),
    [
        ("auto-approvers-exit-node.json", '["tag:subnet-router"]'),
        ("auto-approvers-exit-node-member.json", '["autogroup:member"]'),
        ("auto-approvers-exit-node-not-list.json", '"tag:subnet-router"'),
    ],
)
def test_an_auto_approved_exit_node_fails(fixture, value):
    # ADR-0082 allows no exit node: autoApprovers.exitNode must be absent or
    # [], so anything else fails, whatever it holds.
    result = run_check(FIXTURES / fixture)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "autoApprovers.exitNode" in result.stderr
    assert "not absent or []" in result.stderr
    assert f"autoApprovers.exitNode is {value}, not absent or []" in result.stderr


def test_an_empty_auto_approved_exit_node_list_passes():
    result = run_check(FIXTURES / "auto-approvers-exit-node-empty.json")
    assert result.returncode == 0, result.stderr
    assert "OK" in result.stdout


def test_hujson_fails_with_a_clear_message():
    result = run_check(FIXTURES / "hujson.json")
    assert result.returncode == 2, result.stdout + result.stderr
    assert "not valid JSON" in result.stderr
    assert "HuJSON" in result.stderr


def test_a_key_duplicated_in_another_case_fails():
    # The probes cover a "Src" next to a "src" inside a rule; this covers the
    # containers: an alias and its other-case twin are ambiguous, and the
    # grant itself is owner-only, so only the case conflict can fail it.
    result = run_check(FIXTURES / "case-duplicate-alias.json")
    assert result.returncode == 1, result.stdout + result.stderr
    assert "hosts:" in result.stderr
    assert "differ only in case" in result.stderr


def test_a_key_written_twice_in_the_same_object_fails():
    # json.loads keeps the last value, which is the tag here: without the
    # duplicate check this policy passes.
    result = run_check(FIXTURES / "duplicate-key.json")
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'autoApprovers.routes: key "192.168.0.0/25" appears more than once' in result.stderr


def test_the_issue_policy_with_a_duplicated_route_fails(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(
        '{"autoApprovers": {"routes": {\n'
        '  "192.168.0.0/24": ["tag:subnet-router"],\n'
        '  "192.168.0.0/25": ["group:family"],\n'
        '  "192.168.0.0/25": ["tag:subnet-router"]\n'
        "}}}"
    )
    result = run_check(path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert 'key "192.168.0.0/25" appears more than once' in result.stderr


@pytest.mark.parametrize(
    ("text", "where"),
    [
        ('"grants": [], "grants": []', "the policy:"),
        ('"grants": [{"src": ["autogroup:owner"], "dst": ["*"], "dst": ["*"]}]', "grants[0]:"),
        ('"x": [{"a": {"k": 1, "k": 2}}]', "x[0].a:"),
        ('"hosts": {"a": "1.2.3.4", "a": "1.2.3.4", "a": "1.2.3.4"}', "hosts:"),
        ('"ipsets": {"ipset:x": ["1.2.3.4"], "ipset:x": ["192.168.0.0/24"]}', "ipsets:"),
        ('"x": [[{"k": 1, "k": 2}]]', "x[0][0]:"),
    ],
)
def test_a_duplicated_key_fails_at_any_level_with_its_path(tmp_path, text, where):
    path = tmp_path / "p.json"
    path.write_text(
        '{"tagOwners": {"tag:subnet-router": ["autogroup:owner"]},'
        ' "autoApprovers": {"routes": {"192.168.0.0/24": ["tag:subnet-router"]}},'
        f" {text}}}"
    )
    result = run_check(path)
    assert result.returncode == 1, result.stdout + result.stderr
    assert where in result.stderr
    assert "appears more than once" in result.stderr


def test_no_policy_file_is_a_usage_error():
    result = run_check()
    assert result.returncode == 2
    assert "usage" in result.stderr


def _exit_policy(auto_approvers):
    return {
        "tagOwners": {"tag:subnet-router": ["autogroup:owner"]},
        "autoApprovers": auto_approvers,
        "grants": [{"src": ["autogroup:owner"], "dst": ["192.168.0.0/24"], "ip": ["*"]}],
    }


ROUTES = {"192.168.0.0/24": ["tag:subnet-router"]}


@pytest.mark.parametrize("value", [None, {}, "", False, 0, [""], ["autogroup:owner"]])
def test_any_exit_node_value_but_empty_list_fails(tmp_path, value):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(_exit_policy({"routes": ROUTES, "exitNode": value})))
    result = run_check(path)
    assert result.returncode == 1
    assert "autoApprovers.exitNode is" in result.stderr


@pytest.mark.parametrize("key", ["exitnode", "ExitNode", "EXITNODE"])
def test_a_case_variant_exit_node_key_fails_even_when_empty(tmp_path, key):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(_exit_policy({"routes": ROUTES, key: []})))
    result = run_check(path)
    assert result.returncode == 1
    assert f'key "{key}" is a case variant of "exitNode"' in result.stderr


@pytest.mark.parametrize("routes", [None, [], "x"])
def test_an_exit_node_fails_even_when_routes_is_invalid(tmp_path, routes):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(_exit_policy({"routes": routes, "exitNode": ["tag:x"]})))
    result = run_check(path)
    assert result.returncode == 1
    assert 'autoApprovers.exitNode is ["tag:x"]' in result.stderr
    assert "autoApprovers.routes is missing or not an object" in result.stderr


def test_a_case_variant_routes_key_reports_the_variant_and_the_missing_routes(tmp_path):
    # B1 (accepted, L6): the case variant is named before the missing-routes message.
    path = tmp_path / "p.json"
    path.write_text(json.dumps(_exit_policy({"Routes": ROUTES})))
    result = run_check(path)
    assert result.returncode == 1
    assert 'key "Routes" is a case variant of "routes"' in result.stderr
    assert "autoApprovers.routes is missing or not an object" in result.stderr


@pytest.mark.parametrize(
    "key",
    [
        "::ffff:c0a8:5/128",
        "[::ffff:192.168.0.5]",
        "::FFFF:192.168.0.128/121",
        "192.168.0.5/24",
        "0.0.0.0/0",
        "::/1",
        "fd7a:115c:a1e0:b1a::/64",
        "fd7a:115c:a1e0:b1a:0:ffff:c0a8:80/121",
        "fd7a:115c:a1e0::/48",
    ],
)
def test_more_lan_key_spellings_for_another_tag_fail(tmp_path, key):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(_exit_policy({"routes": {**ROUTES, key: ["tag:other"]}})))
    result = run_check(path)
    assert result.returncode == 1
    assert f'autoApprovers.routes["{key}"] overlaps 192.168.0.0/24' in result.stderr


def test_an_ipv6_key_mapping_to_the_lan_for_exactly_the_tag_passes(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(_exit_policy({"routes": {**ROUTES, "::/0": ["tag:subnet-router"]}})))
    result = run_check(path)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "key",
    [
        "::ffff:10.0.0.0/104",
        # Next to the 4via6 /64, not in it.
        "fd7a:115c:a1e0::/96",
        "fd7a:115c:a1e0:b1b::/64",
        # 4via6 site 7, 10.0.0.0/8.
        "fd7a:115c:a1e0:b1a:0:7:a00:0/104",
        # 4via6 site 7, 192.168.1.0/24: just outside the LAN.
        "fd7a:115c:a1e0:b1a:0:7:c0a8:100/120",
        "::ffff:192.168.1.0/120",
        "192.168.1.0/24",
    ],
)
def test_non_lan_keys_for_another_tag_pass(tmp_path, key):
    path = tmp_path / "p.json"
    path.write_text(json.dumps(_exit_policy({"routes": {**ROUTES, key: ["tag:other"]}})))
    assert run_check(path).returncode == 0
