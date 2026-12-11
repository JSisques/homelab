# Run the shared Traefik with a wildcard certificate (#212)

Objective: LXC `traefik` in `network` (CT 210) runs Traefik from Git with one wildcard certificate `*.homelab.jsisques.net` (ADR-0084). Branch: `feat/shared-traefik` (from `origin/main` 981fa75). Delivery: `ask-on-risk`. Test runners: `tofu test -test-directory=platform/lxc/tests`, the `Traefik config` CI steps run locally with Docker, lychee for docs.

## Specs

Quoted verbatim from issue #212 "Run the shared Traefik with a wildcard certificate".

- S1: "The LXC `traefik` in `network/lxc.yaml`: CT `210`, `192.168.0.210`, 1 core, 1 GiB, 8 GB, tags `lxc`, `network` (ADR-0022, ADR-0025). Traefik and homepage (a later issue) share it, same domain, with per-container CPU and memory limits (ADR-0002)"
- S2: "Traefik in the Compose project of the LXC, image pinned where Renovate updates it, `unless-stopped` (ADR-0048, ADR-0052)"
- S3: "Entry points: `443` with TLS, `80` only redirects to `443`. No router port forward: reachable only from the LAN and the VPN (ADR-0010)"
- S4: "One wildcard certificate `*.homelab.jsisques.net` from Let's Encrypt with the DNS-01 challenge on Cloudflare, with `CLOUDFLARE_DNS_API_TOKEN`, declared by this LXC (ADR-0056, ADR-0034). Certificate Transparency then publishes only the wildcard"
- S5: "The file provider, configured from Git: backends live in other LXC containers, so no Docker labels and no Docker socket mounted"
- S6: "Engram stays behind its own Traefik (ADR-0057); this one never routes to it"
- S7: "A `Traefik config` CI check like `Engram config`: Traefik with its configuration from Git and no network fails when it does not ask its resolver for the wildcard, or publishes any port but `80` and `443`"
- S8: "A run of the `OpenTofu` CI check that fails if `network/lxc.yaml` stops defining it at that address and VMID with that size, or another LXC takes CT `210` or `192.168.0.210`"
- S9: "The decisions are recorded in ADR-0084 (#231): do not write a new ADR; update it only if the implementation changes a decision"
- S10 (acceptance, post-release): "After the release, `https://192.168.0.210/` with `Host: anything.homelab.jsisques.net` presents a valid Let's Encrypt certificate for `*.homelab.jsisques.net`"
- S11 (acceptance): "`http://` is redirected to `https://`"
- S12 (acceptance): "Ports other than `80` and `443` of `192.168.0.210` are closed"
- S13 (definition of done): "Documentation updated in the same PR, as the [documentation policy](https://github.com/JSisques/homelab/blob/main/docs/README.md#documentation-policy) requires" and "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Assumptions (not in the issue):
- A1: the certificate lists `*.homelab.jsisques.net` as main name and `homelab.jsisques.net` as SAN, as ADR-0084 decides for homepage (#214), so #214 does not request a second certificate.
- A2: S12 is enforced by the Proxmox firewall of the LXC (ADR-0065), as for `engram`: inbound `80` and `443` from `192.168.0.0/24` only; the LXC module adds Alloy's `12345` from Prometheus. The VPNs reach it from the LAN: WireGuard masquerades to `192.168.0.209`, Tailscale runs in userspace from `192.168.0.208`.
- A3: no routes yet (#213); `dynamic.yaml` holds none, so every name gets a 404 over TLS with the wildcard.
- A4: the `Traefik config` job runs on every pull request, as `AdGuard Home config` does: it is fast, so no `changed-areas.sh` area (ADR-0089).

## Tasks

| ID | S# | Files | Risk | Route | Status | Commit |
|----|----|-------|------|-------|--------|--------|
| T1 | S1, S4 (declaration), S8, S12 | `network/lxc.yaml`, `platform/lxc/tests/inventory.tftest.hcl`, `.env.example` | item 2 (credential to a new LXC, firewall) | inline | done | ed7be35 |
| T2 | S2-S7, S11 | `network/traefik/**`, `.github/workflows/ci.yml` | item 5 (CI) | inline | done | 304dfdb |
| T3 | S9, S10-S13 | `docs/**` | none (passive docs) | inline | done | 282aa06 |

## Log

- L1 (2026-12-11) Original request: "https://github.com/JSisques/homelab/issues/212", then "Implementarla"; the requirements are the issue body quoted in Specs.
- L2 Exploration: template is the Traefik of `ai/engram` (compose service, static and dynamic config, `Engram config` job ci.yml:986-1080) and the `wireguard_lxc` run of `inventory.tftest.hcl`. `platform/services.yaml` deploys `network/traefik/compose.yaml` by the host's name; the `Compose restart policy` job covers it. `CLOUDFLARE_DNS_API_TOKEN` is already in `.env.example`; ADR-0063 foresaw the shared Traefik declaring the same key.
- L3 Evidence. T1: `tofu test` RED 11 passed, 1 failed (`traefik_lxc`), 16 skipped; GREEN 28 passed; `tofu fmt -check` clean. T2: with no route, Traefik requests nothing for the entry point's domains, and a request without SNI (`https://192.168.0.210/`, S10) would get its self-signed certificate; `tls.stores.default.defaultGeneratedCert` with the resolver makes the wildcard the default certificate, and its request logs `Loading ACME certificates [*.homelab.jsisques.net homelab.jsisques.net]`, which the check greps. The job's run steps executed locally in `docker:29-cli` (bash -e per step, as GitHub does): RED on a mutated copy (a label, port 8080, no default certificate, `permanent: false`): all four steps failed with their `::error`; GREEN on the real files: four steps OK. A Docker socket mount alone is caught (probe with yq 4). Traefik answers a permanent GET redirect with 301, so 301 or 308 is accepted. actionlint (with shellcheck) rc 0. T3: lychee offline with fragments 0 errors. ADR-0084 unchanged (S9): the default certificate and the firewall implement its decisions, they do not change them.
- L5 Independent verification (gentle-ai-verify, baseline 981fa75): S1-S7, S9, S11 pass, S10 and S12 live parts post-release; two blockers, fixed in one correction (d9dc66d). S8: the block moved to `ai/lxc.yaml` still passed `traefik_lxc` (now asserts `domain == "network"`: RED 27/1 on the move, GREEN 28). S13: `docs/repository.md` lacked the `Traefik config` row and its local run line. Advisories taken: the first step also fails on a provider other than `file`, on entry point domains other than the wildcard and the bare name, and on an Engram backend of `tcp` or `udp` (each mutation RED, real files GREEN). No duplicate ACME order with a route on `websecure` (verifier's probe). Prometheus, health and services loop over `groups['all']`: no host list to extend.
- L6 Native review (lineage review-c8f5afa501b4f1b7, lenses risk/reliability, consent granted): approved and acknowledged on d9dc66d. Advisory findings taken afterwards (dc23712): a router with a `tls` of its own fails the first step (RED with `certResolver` on a sample router, GREEN without it), and the offline request step prints Traefik's last 30 log lines when the wildcard request is missing. Left as a follow-up: a token per LXC instead of the shared zone-wide `CLOUDFLARE_DNS_API_TOKEN` (R1, accepted by ADR-0063); the existing `wireguard_lxc` run does not pin its domain either.
- L4 Not covered (post-release, S10-S12 on the real LXC): the real Let's Encrypt order through Cloudflare, the 404 with a verified certificate, the firewall from the LAN. After merge: add `Traefik config` to the required checks (`docs/repository.md#branch-protection`) once it has run on `main`.
