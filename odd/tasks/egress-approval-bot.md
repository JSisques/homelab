Objective: approval bot for temporary egress domains (issue #146). Branch `feat/egress-approval-bot`, worktree `homelab-worktrees/egress-approval-bot`.
Delivery: ask-on-risk. Runner: pytest + ruff (Python 3.13, stdlib only), CI `Python` and `Squid config` jobs.

## Specs

- S1 "Python in this repository, running in the `egress-proxy` LXC"
- S2 "Reads denials from the Squid access log and sends the owner a Telegram message with the domain"
- S3 "Accepts replies only from the owner's chat"
- S4 "On approval, writes the domain to the temporary allowlist with an expiry and runs `squid -k reconfigure`. Expired entries are removed"
- S5 "Expiry: 24 hours. Ending it earlier, when the issue ends (ADR-0032), needs a signal from smith and is left to a follow-up issue"
- S6 "The approval bot token is declared only by the `egress-proxy` inventory (ADR-0034, ADR-0035)"
- S7 "Approvals and expiries are logged to Loki"
- S8 "Tests: log parsing, replies from another chat ignored, expiry"
- S9 "An approved domain is reachable within a minute, and denied again after it expires"
- S10 "A reply from a chat other than the owner's changes nothing"
- S11 "Documentation updated in the same PR" / "Any new check is added in the same PR as the first code it checks (ADR-0023)"

Assumptions: the bot code lives in `network/approval-bot/` (not `network/<lxc>/`, which services.yaml copies); a role `approval_bot` installs it with a systemd service started by a `.path` unit once `/opt/services/.secrets` exists; the owner approves with an inline button; state is a JSON file that is authoritative for temporary.txt.

## Tasks

- T1 S1-S5,S7,S8,S10: Python package + unit tests, CI `Python` job covers it. Route: inline. Status: done (RED: ModuleNotFoundError; GREEN: 43 passed, ruff clean, in python:3.13-slim)
- T2 S1,S6,S9,S10,S11: role, inventory, .env.example, end-to-end step in `Squid config` with a fake Telegram API. Route: inline. Status: in progress (actionlint, ansible-lint pending re-run; local squid job running)
- T3 S11: docs (network.md, platform.md, ADR-0062 Proposed, repository.md, post-release-checks.md). Route: inline. Status: done, pending links check

## Log

- L1 (2026-12-01) "En un worktree nuevo tenemos que hacer esta issue https://github.com/JSisques/homelab/issues/146"
- L2 Explorer map: Squid native log at /var/log/squid/access.log; temporary.txt created empty, never overwritten by deploy; secrets land in /opt/services/.secrets (services.yaml runs after base.yaml); no Telegram client exists; Alloy ships the journal to Loki.
