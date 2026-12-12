# DNS fallback runbook while the host is down

Objective: runbook of the manual DNS fallback decided by ADR-0085 in `docs/domains/network.md` (#216).
Branch: `feat/dns-fallback-runbook`. Delivery: single PR. Checks: lychee docs-links (`--offline --include-fragments`), structural readback.

## Specs

- S1: "The decision is recorded in ADR-0085: do not write a new ADR; update it only if following the runbook changes a decision"
- S2: "The runbook in `docs/domains/network.md`, next to \"Point the LAN at the replicas\":"
  - S2a: "When to use it: the dead man's switch alerts that the host did not come back (ADR-0005), and the household has no DNS"
  - S2b: "Set the router's DHCP to hand out the router itself as DNS server, and how a client renews its lease to pick it up at once"
  - S2c: "Undo it once the host is back: DHCP hands out `192.168.0.203` and `192.168.0.204` again"
  - S2d: "What does not work meanwhile: ad blocking, and names under `homelab.jsisques.net`"
- S3: "`docs/domains/network.md` stops listing the DNS during host reboots as open, and links ADR-0085"
- S4 (acceptance, manual, owner only): "The runbook was followed once end to end: router to its own DNS, a client resolves `example.com`, router back to the replicas, the client resolves `engram.homelab.jsisques.net` again"
- S5: "Documentation updated in the same PR, as the documentation policy requires"

Assumption: the router model and UI are not documented anywhere in the repo, so the router steps stay generic, like the existing "Point the LAN at the replicas" table.

## Tasks

| ID | Specs | Files | Route | Risk | Status | Commit |
|----|-------|-------|-------|------|--------|--------|
| T1 | S1, S2a-S2d, S3, S4 (listed as a pending check), S5 | `docs/domains/network.md`, `docs/post-release-checks.md` | delegated (full delegation mode) | none | done | 63b8818 |
| T2 | S4 | router (outside the repo) | owner | none | pending (manual) | |

## Log

- L1 (2026-12-12): Full delegation mode, input `https://github.com/JSisques/homelab/issues/216`. Issue body quoted in Specs.
- L2: Explorer map: ADR-0085 at `docs/decisions/0085-dns-while-the-host-is-down.md` (already indexed in `docs/decisions/README.md`). Section `### Point the LAN at the replicas` at `docs/domains/network.md:107-122`; the open sentence is at :122. `docs/open-questions.md` has no DNS entry, so nothing to remove there. Stale mentions in accepted ADR-0016:30 and ADR-0060:43 are left as is: accepted ADRs are never edited (docs/README.md:33).
- L3: `docs/post-release-checks.md:16` records that the router has a single DNS field (set to `192.168.0.203` on 2026-12-03), so the undo step names both addresses but notes the single field. Manual acceptance checks live in `docs/post-release-checks.md` until checked (network.md:126), so S4 is listed there as a pending check; the owner runs it (T2).
- L4: T1 gate: `git diff --stat` only the two allowed files (+38/-1); lychee via docker `--offline --include-fragments`: 1635 OK, 0 errors. Committed 63b8818. No ADR edited (S1).
