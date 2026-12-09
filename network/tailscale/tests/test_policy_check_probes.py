"""Verifier probes for policy_check.py (S7, S9): adversarial policies."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "policy_check.py"
BASE = {
    "tagOwners": {"tag:subnet-router": ["autogroup:owner"]},
    "autoApprovers": {"routes": {"192.168.0.0/24": ["tag:subnet-router"]}},
    "grants": [{"src": ["autogroup:owner"], "dst": ["192.168.0.0/24"], "ip": ["*"]}],
}
MEMBER = ["autogroup:member"]


def run_text(tmp_path, text):
    path = tmp_path / "policy.json"
    path.write_text(text, encoding="utf-8")
    return subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)


def run(tmp_path, policy):
    return run_text(tmp_path, json.dumps(policy))


def with_grant(src, dst, **extra):
    return {**BASE, "grants": [*BASE["grants"], {"src": src, "dst": dst, "ip": ["*"]}], **extra}


NESTED = {"ipset:a": ["ipset:b"], "ipset:b": ["192.168.0.128/25"]}


@pytest.mark.parametrize(
    "policy",
    [
        with_grant(MEMBER, ["192.168.0.10/32"]),
        with_grant(MEMBER, ["192.168.0.0/16"]),
        with_grant(MEMBER, ["0.0.0.0/0"]),
        with_grant(["autogroup:owner", "autogroup:member"], ["192.168.0.5"]),
        with_grant(["autogroup:owner", "tag:x"], ["192.168.0.0/24"]),
        with_grant("autogroup:member", ["192.168.0.0/24"]),
        with_grant(MEMBER, ["192.168.0.0/24"], via=["tag:subnet-router"]),
        with_grant(MEMBER, ["autogroup:internet"]),
        with_grant(MEMBER, ["ipset:a"], ipsets=NESTED),
        with_grant(MEMBER, ["ipset:a"], ipsets={"ipset:a": ["ipset:a"]}),
        {**BASE, "acls": [{"action": "accept", "src": MEMBER, "dst": ["*:22"]}]},
        {**BASE, "acls": [{"action": "accept", "src": MEMBER, "dst": ["192.168.0.5:1-65535"]}]},
        {**BASE, "acls": [{"action": "accept", "users": ["*"], "ports": ["*:*"]}]},
        {**BASE, "nodeAttrs": [{"target": ["autogroup:danger-all"], "attr": ["x"]}]},
    ],
)
def test_a_policy_letting_a_non_owner_near_the_lan_fails(tmp_path, policy):
    assert run(tmp_path, policy).returncode == 1


def test_the_owner_through_the_subnet_router_passes(tmp_path):
    policy = with_grant(["autogroup:owner"], ["192.168.0.0/24"], via=["tag:subnet-router"])
    assert run(tmp_path, policy).returncode == 0


# B1: a key spelled with other capitals (the legacy "ACLs"/"Users"/"Ports"
# form) must not let a rule bypass the check: fail closed.
@pytest.mark.parametrize(
    "policy",
    [
        {**BASE, "ACLs": [{"Action": "accept", "Users": ["*"], "Ports": ["*:*"]}]},
        {**BASE, "Grants": [{"src": ["*"], "dst": ["*"], "ip": ["*"]}]},
        {**BASE, "grants": [{**BASE["grants"][0], "Src": MEMBER}]},
    ],
)
def test_a_rule_under_a_differently_cased_key_fails(tmp_path, policy):
    assert run(tmp_path, policy).returncode != 0


def test_an_empty_file_fails(tmp_path):
    assert run_text(tmp_path, "").returncode == 2
