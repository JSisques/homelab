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
- A2: IPv6 keys do not overlap `192.168.0.0/24` and pass, except IPv4-mapped ones (`::ffff:192.168.0.0/120`), which are treated as the IPv4 range they map (T1b, from the T1 verify advisory).

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S1, S3, S4, S5 | `network/tailscale/policy_check.py`, `network/tailscale/tests/test_policy_check.py`, `network/tailscale/tests/fixtures/*` | item 2 (security guard) | delegated (full delegation) | done (RED 4 failed → GREEN 50 passed) | 329afd2 |
| T2 | S2, S3, S5 | same as T1 | item 2 (security guard) | delegated (full delegation) | done (RED 3 failed → GREEN 54 passed) | 95b7e23 |
| T1b | S1, S3 | same as T1 | item 2 (security guard) | delegated (full delegation) | done (RED 2 failed → GREEN 67 passed; one gate retry for a wrong docstring prefix) | 4757ad6 |
| T3 | S6 | `docs/domains/network.md`, `docs/repository.md` | none (passive docs) | delegated (full delegation) | done (structural readback) | f6911a6 |

## Log

- L1 (2026-12-11) Original input: "en un worktree https://github.com/JSisques/homelab/issues/255" (full delegation mode); requirements are the issue body quoted in Specs.
- L2 Exploration: rule at `policy_check.py:285-301` reads only `routes.get("192.168.0.0/24")`; `_networks` :90-97 parses CIDRs, `_reaches_lan` :208-211 checks overlap; tests run the script by subprocess with JSON fixtures in `tests/fixtures/` (`test_policy_check.py:28-44` parametrized failing set, :76-80 autoApprovers asserts); docs rule list at `docs/domains/network.md:217` and `docs/repository.md:158`.
- L3 T1 (329afd2): worker RED 4 failed / GREEN 50 passed; differential vs base on 15 existing inputs: 0 differences; gate re-run green (pytest 50 passed, ruff clean, policy.json OK) in Docker `smith-daemon-test:latest` (host has no Python).
- L4 T1 verify (Opus): S1, S3, S4, S5 met, no blockers. Advisories: IPv4-mapped IPv6 keys (`::ffff:192.168.0.0/120`) pass, adopted as T1b; duplicated JSON keys resolve to the last value (pre-existing, not in #255 scope, follow-up). Probe regression tests handed to T1b.
- L5 T2 (95b7e23) RED 3 failed / GREEN 54 passed, differential 0 diffs on 20 existing inputs. T1b (4757ad6) RED 2 failed / GREEN 67 passed; one gate retry fixed a wrong prefix in two docstrings. T3 (f6911a6) docs readback, 1 line per file. Next: final verify over d5be180..HEAD.
- L6 Final verify (Opus) over d5be180..d627d2d: S1-S6 met, S3 with test gaps. B1: a policy with an invalid or case-variant `routes` now also prints the `autoApprovers` case-variant line before the routes message (exit code unchanged, 1). Decision: accepted, the extra line names the real cause; pinned by a test in the correction round. Advisories left as follow-ups: IPv6 supernets of `::ffff:0:0/96` (`::ffff:0:0/95`, `::/0`) pass per A2; duplicated JSON keys resolve to the last value (pre-existing).
- L7 Correction round (3c2667f): 22 characterization tests from the final verify pinned (89 passed, ruff clean, policy.json OK); B1 recheck: its pinning test passes. Feature closed; push and PR are the user's call.
