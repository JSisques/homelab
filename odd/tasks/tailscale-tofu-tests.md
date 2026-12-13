Objective: assert the Tailscale resources in the OpenTofu tests (#257).
Branch: feat/tailscale-tofu-tests. Delivery: single-pr. Test runner: `tofu test -test-directory=platform/lxc/tests` from the repository root.

## Specs

- S1: "`tailscale_dns_split_nameservers` resolves `homelab.jsisques.net` with exactly `192.168.0.203` and `192.168.0.204` (ADR-0056, ADR-0060)"
- S2: "`tailscale_acl` reads `network/tailscale/policy.json`"
- S3: "Changing a nameserver address or the domain in `tailscale.tf` fails `tofu test`"
- S4: "`tofu test -test-directory=platform/lxc/tests` passes on the current code"
- S5: "Documentation updated in the same PR, if the test layout in the docs changes, as the documentation policy requires". Assumption: asserts go in the existing `root.tftest.hcl`, so the layout does not change; the `OpenTofu` CI row in `docs/repository.md`, which lists what `tofu test` catches, gains the Tailscale resources so it stays accurate.

## Tasks

| ID | Specs | Files | Risk | Route | Status | Commit |
|----|-------|-------|------|-------|--------|--------|
| T1 | S1-S5 | platform/lxc/tests/root.tftest.hcl, docs/repository.md | none | delegated (gentle-ai-worker, full delegation mode) | done | 8a90a6e |

## Log

- L1 (2026-12-12): Full Delegation Mode. Input: https://github.com/JSisques/homelab/issues/257
- L2: Explorer map: `tailscale.tf:7-12` `tailscale_acl.policy` with `acl = file("${path.module}/network/tailscale/policy.json")`; `tailscale.tf:17-20` `tailscale_dns_split_nameservers.homelab` with `domain = "homelab.jsisques.net"`, `nameservers = ["192.168.0.203", "192.168.0.204"]`. `root.tftest.hcl` has one `run "repository_inventories" { command = plan }` with mocked proxmox and tailscale and no asserts. CI runs from the repository root (`.github/workflows/ci.yml:127-148`, tofu 1.13.10). Local tofu is v1.13.10.
- L3: T1 worker evidence: RED on a nameserver mutation (192.168.0.203 -> .205), a domain mutation (lab.jsisques.net) and an acl mutation (renovate.json), each failing exactly its assert, with `tailscale.tf` reverted after each; GREEN `tofu test -test-directory=platform/lxc/tests`: 29 passed, 0 failed; `tofu fmt -check -recursive` clean; lock file unchanged. Parent gate: diff only in the two surfaces, re-ran `tofu test`: 29 passed. Committed 8a90a6e.
