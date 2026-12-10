# Keep vpn.jsisques.net pointing at the home's public IP (#210)

Objective: a systemd timer in LXC `wireguard` keeps the unproxied `A` record `vpn.jsisques.net` at the home's public IP (ADR-0083, endpoint row). Branch: `feat/wireguard-ddns` (from `origin/main` 33d4441). Delivery: `ask-on-risk`. Test runners: `tofu test -test-directory=platform/lxc/tests`, pytest (Python CI job), ansible-lint.

## Specs

Quoted verbatim from issue #210 "Keep vpn.jsisques.net pointing at the home's public IP".

- S1: "A systemd timer in the `wireguard` LXC that reads the current public IP and, only when it differs, updates the `A` record `vpn.jsisques.net` through the Cloudflare API"
- S2: "Not proxied by Cloudflare (WireGuard is UDP), with a short TTL"
- S3: "Its own Cloudflare API token, `CLOUDFLARE_DDNS_API_TOKEN`, declared only by the `wireguard` LXC (ADR-0034), restricted to editing DNS of the `jsisques.net` zone. It is not `CLOUDFLARE_DNS_API_TOKEN`, the token for certificates, so a leak of one does not grant the other's use. How to create it, in the docs"
- S4: "Each update and each failure logged in the journal, so Alloy ships it to Loki"
- S5: "Client configurations from #209 use `vpn.jsisques.net:51820` as endpoint"
- S6: "An entry in `docs/domains/network.md`, and how to check it, also in `docs/post-release-checks.md`"
- S7 (acceptance, post-release): "After the release, `vpn.jsisques.net` resolves to the home's public IP"
- S8 (acceptance): "With the record set by hand to another address, the next run of the timer restores it, and the update is in Loki"
- S9 (acceptance): "A run with an unchanged IP makes no write to Cloudflare"
- S10 (definition of done): "Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires" and "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Assumptions (not in the issue):
- A1: the updater is a stdlib-only Python script, `network/wireguard/ddns.py`, tested by the existing Python CI job; the role installs it as `/usr/local/sbin/wireguard-ddns`.
- A2: the public IP is read from `https://api.cloudflare.com/cdn-cgi/trace` over IPv4 only (L3). The current value is read from the Cloudflare record itself, so a hand edit is restored (S8). Zone and record are looked up by name: "Zone / DNS / Edit" on the zone is enough. A missing record is created.
- A3: every 5 minutes, TTL 60. An unchanged run logs nothing; systemd still logs the run.
- A4: the script reads only `CLOUDFLARE_DDNS_API_TOKEN` from `/opt/services/.secrets`, which `platform/services.yaml` writes after the role; until then runs fail and log why.
- A5: S5 is already true: `new_client.py` defaults to `vpn.jsisques.net:51820` (#209); only the docs line "Until that record exists" changes.

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S3 (declaration, check) | `.env.example`, `network/lxc.yaml`, `platform/lxc/tests/inventory.tftest.hcl` | item 2 (credential) | inline | done | 7de7198 |
| T2 | S1, S2, S4, S9 | `network/wireguard/ddns.py`, `network/wireguard/tests/test_ddns.py`, `network/wireguard/pyproject.toml` | item 2 (credential) | inline | done | 237576b, b4c8af9 |
| T3 | S1, S4 | `platform/roles/wireguard/**` | none | inline | done | 855360b |
| T4 | S3 (docs), S5, S6, S7, S8, S10 | `docs/**` | none (passive docs) | inline | done | 604c8ad |

## Log

- L1 (2026-12-10) Original request: "Tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/210"; the requirements are the issue body quoted in Specs.
- L2 Exploration: ADR-0083 already decides the endpoint (no new ADR). Patterns: secret file reading as `engram-backup.sh` `secret()`, timer as `engram_backup`, script copy as `approval_bot`. No CI change: the Python job already runs `network/wireguard` tests.
- L3 Evidence. T1: tofu test RED 26/1 (wireguard_lxc), GREEN 27 passed, fmt clean. T2: pytest RED 15 failing (no script), GREEN; then `https://1.1.1.1` failed on the owner's network (router answers it with an untrusted certificate), so the trace moved to `api.cloudflare.com` read over IPv4 via `source_address=("0.0.0.0", 0)`: RED (an IPv6-only trace was reached, rc 0), GREEN 40 passed, ruff clean. Real checks in debian:trixie: the trace over IPv4 returns a v4 address; a fake token against the real API fails with "GET /zones: HTTP 400: 6003 Invalid request headers", rc 1, no token in output. T3: systemd-analyze verify rc 0 on both units, `*:0/5` normalizes to every 5 minutes; ansible-lint 26.11.1 whole repo rc 0 (2 known ignored warnings). T4: lychee offline 0 errors. gitleaks on main..HEAD: no leaks.
- L5 Independent verification (gentle-ai-verify): no blockers; S1-S6, S10 pass, S7-S9 live parts post-release. Its non-blocking suggestions were taken in one correction: the token is redacted from any error text, a non-dict or malformed API answer and a non-ASCII token fail with one line instead of a traceback, and a settings-only update logs "updated <name> at <ip>: proxied true to false, TTL 1 to 60". RED 5 failing, GREEN 45 passed, ruff clean.
- L6 Native review (lineage review-ebefa7ee6b716d13, lenses risk/resilience/reliability, consent granted): approved and acknowledged on ea7ba37. Advisory findings taken afterwards: the documented Loki query hid failures starting in uppercase (now `|= "wireguard-ddns: "`), `TimeoutStartSec=2min` on the oneshot unit, non-UTF-8 bodies decoded with replacement (RED 2, GREEN 47), and how to stop the timer by hand. Left as follow-ups: no alert for a persistently failing updater (monitoring, #211), tighter systemd sandboxing (DynamicUser/LoadCredential or an empty CapabilityBoundingSet), and tests for an empty zone list and an unreachable API.
- L4 Not covered (post-release, S7-S9 on the real LXC and Cloudflare zone): the token's real permissions, the first real create or update, Loki ingestion of the unit's journal.
