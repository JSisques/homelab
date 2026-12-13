# Release 5 definition

Objective: record the decisions of release 5 (service backups, NAS backup, PBS, Hermes) as ADRs, add `ROADMAP.md`, then open one issue per piece after the owner confirms a summary. Branch `docs/release-5-definition` (base `767279c`). Delivery: one pull request, documentation only. Runner: none (passive documentation; structural readback).

## Specs

- S1: "Si, crea primero las adr y luego las issues pero enseñamelas a modo resumen y te confirmo"
- S2: "ademas quiero un documento ROADMAP.md (es nuevo) donde se apuntará lo que haremos siguiente"
- S3: The ADRs record the decisions the owner took on 2026-12-13, one by one, without adding requirements the owner did not take (assumption: the scope ADR amends ADR-0012, as ADR-0081 did)
- S4: The documentation policy of `docs/README.md`: resolved open questions are removed from `docs/open-questions.md` with a link to their ADR; the ADR index lists every new ADR

## Tasks

| ID | S# | Files | Route | Status | Commit |
|----|----|-------|-------|--------|--------|
| T1 | S1, S3, S4 | `docs/decisions/0090`-`0095`, `docs/decisions/README.md`, `docs/decisions/0012-rollout-order.md`, `docs/open-questions.md`, `docs/domains.md` | inline (no writer trigger: one unit of documentation) | done | `14497c3` |
| T2 | S2 | `ROADMAP.md`, `docs/README.md` | inline | done | `5026dfa` |
| T3 | S1 | GitHub issues | inline, only after the owner confirms the summary | pending | |

## Log

- L1 (2026-12-13, owner, verbatim): "Si, crea primero las adr y luego las issues pero enseñamelas a modo resumen y te confirmo, ademas quiero un documento ROADMAP.md (es nuevo) donde se apuntará lo que haremos siguiente"
- L2: Checks done before writing: PBS recommends at least 4 GiB of memory (installation docs), so the PBS VM gets 4 GiB fixed instead of ballooning down to 2; PBS sends metrics only to InfluxDB, so its alerts come from Alloy and a textfile script; a Google OAuth app in "Testing" gets refresh tokens that expire in 7 days; OpenAI says the prepaid balance is not an instantaneous cutoff (it can go negative).
- L3: The QNAP MCP connection (read-only use, closed by the runtime mid-check) reported a TS-451D2, QTS 5.2.9, two healthy 4 TB disks, and no storage pool, which suggests a static volume without snapshots. Recorded in ADR-0093; the owner confirms it in the storage panel. Lychee offline: 0 errors.
- L4: T3 waits for the owner to confirm the summary of issues.
