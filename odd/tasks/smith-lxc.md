Objective: issue #149, the smith LXC with its Proxmox firewall: no LAN, internet only through the egress proxy (ADR-0032).
Branch: feat/smith-lxc, worktree ../homelab-worktrees/smith-lxc. Delivery: single-pr (one behaviour; size exception explained if over 400 lines).
Test runner: tofu test (Linux container), ansible-lint, CI job "Squid config" (docker), lychee, actionlint.

## Specs

- S1: "`smith` LXC with Docker from the platform base". Assumption: CT 207, 192.168.0.207 (reserved by ADR-0061), domain `ai`; 2 cores, 4096 MiB, 32 GB.
- S2: "Proxmox firewall managed with OpenTofu: outbound only to the proxy port, to `443` of the `engram` LXC, and the monitoring paths every LXC uses. Everything else is dropped, DNS included". Decided (L2): the datacenter switch (needs Sys.Modify) lives in host.yaml as root, with ACCEPT policies; the container rules and options in OpenTofu (VM.Config.Network, already granted). Monitoring paths: inbound 12345 from 192.168.0.202 (Prometheus scrapes Alloy), outbound 192.168.0.202:3100 (Alloy pushes to Loki).
- S3: "Ansible keeps reaching it through the host (ADR-0038)"
- S4: "`/etc/hosts` with the proxy and `engram.homelab.jsisques.net`"
- S5: "`HTTPS_PROXY` and `HTTP_PROXY` for the daemon and the work containers". Interpreted: the Docker daemon (pulls) and containers started by the Docker CLI. Containers get the proxy by IP: they do not inherit the LXC's /etc/hosts and have no DNS.
- S6 (L2): packages for smith: apt over HTTPS through the proxy; `deb.debian.org`, `download.docker.com` and `apt.grafana.com` added to the permanent allowlist.
- S7 (L2): engram inbound firewall from ADR-0063 included: inbound DROP except `443` from the LAN and Alloy from monitoring; outbound unchanged.
- AC1: "From the LXC: `github.com` through the proxy works; a direct connection to `1.1.1.1:443` fails; a DNS query to any resolver fails; the Proxmox host, the deploy agent and the NAS cannot be reached"
- AC2: "The same holds from inside a Docker container in the LXC"
- AC3: "Logs reach Loki"
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"

## Tasks

- T1 [S1, S2, S7, DoD2] inline: inventory `firewall` key parsed and validated; LXC module firewall options, rules and NIC flag; smith and engram in ai/lxc.yaml; tofu tests. Status: done, 6e4ba9e. RED: unsupported attributes/resources; GREEN: tofu test 22/22 (Linux container)
- T2 [S2] inline: host.yaml enables the datacenter firewall with ACCEPT policies, host firewall off. Status: done, 6e4ba9e. ansible-lint production passes; runs only on the real host (post-release check)
- T3 [S3-S6, DoD2] inline: egress tasks in the base role (hosts, apt proxy, HTTPS sources, Docker daemon drop-in and CLI proxies, play environment); allowlist; CI step "Check smith installs its packages through the proxy". Status: done, 6e4ba9e. RED: 5 errors without the 3 allowlist domains; GREEN locally (Docker Desktop, Git Bash harness)
- T4 [DoD1, AC1-AC3] inline: ADR-0065, ai.md (smith LXC, egress, acceptance commands), network.md, platform.md (Firewall section), post-release checks, decisions README, repository.md. Status: done, 6e4ba9e. lychee --offline 0 errors
- Verification: Risk item 2 (security) + item 5 (host firewall). RDD assess (escalated item 2): high, review_due=true. Independent verifier: B1 (base role read `HTTPSProxy`; docker info JSON key is `HttpsProxy`: base.yaml failed on smith before Alloy) and B2 (unknown firewall keys such as `outbund` or `proto` accepted: outbound fail-open) fixed in 9bb1cb9; firewall semantics, token privileges and host.yaml idempotence confirmed against Proxmox source. Advisories: future VPN sources without SNAT would be dropped by engram. Recheck of B1/B2: both resolved, no regressions (verifier scratch removed). Native review: unavailable (immutable_review_transport_unsupported, OpenCode 2.4.1); user chose to continue without reporting.

## Log

- L1 (2026-12-01, user): "En un worktree nuevo tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/149"
- L2 (2026-12-01, user answers): datacenter switch "host.yaml as root (Recommended)"; packages "apt over HTTPS via the proxy (Recommended)"; engram firewall "Include it (Recommended)".
- L3 (evidence): bpg 0.124.0 has proxmox_virtual_environment_firewall_options/_rules with container_id; container-level firewall API needs VM.Config.Network, cluster options need Sys.Modify. Deploy order: tofu apply, host.yaml, base.yaml, services.yaml. Template debian-13-standard_13.6-1 ships python3, ca-certificates, http sources (deb.debian.org, security.debian.org). apt.grafana.com, download.docker.com, deb.debian.org/debian-security answer 200 over HTTPS with no redirect (package files included).
- L4 (evidence): template has wget, dig, getent, no curl. bpg containerUpdate sends features only on change, but reboots on any network_interface change: engram reboots once on deploy (documented). Docker CLI `proxies` config injects env into containers; containers get the proxy by IP. Docker restart driven by `docker info` HTTPSProxy/NoProxy instead of a handler, so a failed run converges. Play-level environment resolves from base role defaults on ansible-core 2.19.11. Issue numbers: daemon #152, work container #153, image #151.
- L5 (checks): tofu fmt/validate/test 22/22; ansible-lint 26.11.1 production; actionlint 1.7.12; lychee --offline 0 errors; gitleaks no leaks; git diff --check clean. Size 900 insertions / 15 deletions: one behaviour (LXC + firewall + egress + checks + docs), size exception like #173. Commit 6e4ba9e.
- L6 (2026-12-01): verifier B1/B2. RED: firewall_unknown_key fails (missing expected failure); GREEN: tofu test 25/25. B1 confirmed with local `docker info --format json` (keys HttpsProxy, NoProxy); fixed conditions evaluate without error in an Ansible probe; CI guard with jq: new keys exit 0, old key exit 1 (locally Git Bash lacks jq; ubuntu-latest has it). ansible-lint, actionlint, diff --check re-run green. Commit 9bb1cb9. Total vs origin/main: 1001 insertions, 15 deletions. A3 (dig in template) already verified in L4.
- L8 (2026-12-01, user): "Crea la pr en una sola"; draft approved ("si"). PR #176 opened from feat/smith-lxc (single PR, size exception).
- L9 (2026-12-01, user): "REvisa el ci, falla squid". Cause: the smith CI container kept 192.168.0.207 on the lan network, so the next step's clients failed with "Address already in use". Fixed with a trap that removes it (524171c); locally the three steps pass in sequence; PR CI all green (run 46624137272).
- L10 (2026-12-01, user): "Mergeado". #176 merged as 0adfdb6; CI on main in progress at close. Worktree smith-lxc and local branch removed. No new required check (the egress check is a step of `Squid config`). Remaining: release deploy, then the #149 post-release checks (engram reboots once).
- L7 (2026-12-01, user): native review refused at preflight; answer "Continue without reporting". Next: push and PR are the user's decision; after deploy, the post-release checks of #149 (AC1-AC3 need the real host; engram reboots once).
