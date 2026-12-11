# Check every auto-approved route in the tailnet policy (#255)

Objective: the tailnet policy check fails on any auto-approved LAN route not owned by `tag:subnet-router` and on any auto-approved exit node. Branch: `feat/tailnet-autoapprovers` (worktree `homelab-worktrees/tailnet-autoapprovers`, from `origin/main` d5be180). Delivery: `ask-on-risk`. Test runner: `cd network/tailscale && pytest`, plus `ruff check` / `ruff format --check`.

## Specs

Quoted verbatim from issue #255 "Check every auto-approved route in the tailnet policy".

- S1: "The check fails when any `autoApprovers.routes` key overlapping `192.168.0.0/24` is approved for anything other than exactly `[\"tag:subnet-router\"]`"
- S2: "Decide what `autoApprovers.exitNode` may hold, and fail otherwise"
- S3: "A failing fixture per case in `network/tailscale/tests/`"
- S4 (acceptance): "A policy that auto-approves `192.168.0.0/25` for another tag or group fails the check"
- S5 (acceptance): "The real `network/tailscale/policy.json` still passes"
- S6 (definition of done): "Documentation updated in the same PR (the rule list in `docs/domains/network.md`), as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires"

Decisions and assumptions (not in the issue):
- D1 (S2): `autoApprovers.exitNode` must be absent or an empty list. Reason: ADR-0082:13 "No exit node" and `docs/domains/network.md:182` "no exit node"; nothing in the repository approves one.
- A1: a route key that is not a valid CIDR fails the check: whether it overlaps the LAN cannot be decided, so the check fails closed. The `192.168.0.0/24` key itself stays required (current behaviour kept).
- A2: IPv6 keys never overlap `192.168.0.0/24` and pass, as `_reaches_lan` treats IPv4 only.

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S1, S3, S4, S5 | `network/tailscale/policy_check.py`, `network/tailscale/tests/test_policy_check.py`, `network/tailscale/tests/fixtures/*` | item 2 (security guard) | delegated (full delegation) | pending | |
| T2 | S2, S3, S5 | same as T1 | item 2 (security guard) | delegated (full delegation) | pending | |
| T3 | S6 | `docs/domains/network.md`, `docs/repository.md` | none (passive docs) | delegated (full delegation) | pending | |

## Log

- L1 (2026-12-11) Original input: "en un worktree https://github.com/JSisques/homelab/issues/255" (full delegation mode); requirements are the issue body quoted in Specs.
- L2 Exploration: rule at `policy_check.py:285-301` reads only `routes.get("192.168.0.0/24")`; `_networks` :90-97 parses CIDRs, `_reaches_lan` :208-211 checks overlap; tests run the script by subprocess with JSON fixtures in `tests/fixtures/` (`test_policy_check.py:28-44` parametrized failing set, :76-80 autoApprovers asserts); docs rule list at `docs/domains/network.md:217` and `docs/repository.md:158`.
