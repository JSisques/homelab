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
- A2: the public IP is read from `https://1.1.1.1/cdn-cgi/trace` (an IPv4 literal, so the answer is the IPv4 address). The current value is read from the Cloudflare record itself, so a hand edit is restored (S8). Zone and record are looked up by name: "Zone / DNS / Edit" on the zone is enough. A missing record is created.
- A3: every 5 minutes, TTL 60. An unchanged run logs nothing; systemd still logs the run.
- A4: the script reads only `CLOUDFLARE_DDNS_API_TOKEN` from `/opt/services/.secrets`, which `platform/services.yaml` writes after the role; until then runs fail and log why.
- A5: S5 is already true: `new_client.py` defaults to `vpn.jsisques.net:51820` (#209); only the docs line "Until that record exists" changes.

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S3 (declaration, check) | `.env.example`, `network/lxc.yaml`, `platform/lxc/tests/inventory.tftest.hcl` | item 2 (credential) | inline | pending | |
| T2 | S1, S2, S4, S9 | `network/wireguard/ddns.py`, `network/wireguard/tests/test_ddns.py`, `network/wireguard/pyproject.toml` | item 2 (credential) | inline | pending | |
| T3 | S1, S4 | `platform/roles/wireguard/**` | none | inline | pending | |
| T4 | S3 (docs), S5, S6, S7, S8, S10 | `docs/**` | none (passive docs) | inline | pending | |

## Log

- L1 (2026-12-10) Original request: "Tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/210"; the requirements are the issue body quoted in Specs.
- L2 Exploration: ADR-0083 already decides the endpoint (no new ADR). Patterns: secret file reading as `engram-backup.sh` `secret()`, timer as `engram_backup`, script copy as `approval_bot`. No CI change: the Python job already runs `network/wireguard` tests.
