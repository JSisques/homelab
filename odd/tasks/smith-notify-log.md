Objective: issue #154, smith tells the owner on Telegram when a pull request is ready or smith is blocked, and logs every GitHub action and the Claude quota of each issue to Loki as structured lines (ADR-0030, ADR-0033).
Branch: feat/smith-notify-log. Delivery: ask-on-risk; work-unit commits, U1 (daemon code) then U2 (work container, role, Squid, CI, docs).
Test runner: pytest and ruff in `ai/smith/daemon/` (CI job "Python"); the CI job "smith daemon" run locally; ansible-lint/yamllint; shellcheck; lychee --offline.

## Specs

- S1: "The notification bot only sends, it never reads messages"
- S2: "Messages: pull request ready for review, blocked with its reason, quota exhausted"
- S3: "Structured logs to Loki: every GitHub action attempted, and the Claude quota used per issue"
- AC1: "A ready pull request sends one Telegram message with its link"
- AC2: "A message sent to the bot changes nothing"
- AC3: "A Loki query by issue shows its actions and quota"
- DoD1: "Documentation updated in the same PR, as the documentation policy requires"
- DoD2: "Any new check is added in the same PR as the first code it checks (ADR-0023)"

### Owner decisions (L2)

- D1 Egress: `api.telegram.org` joins Squid's permanent allowlist for the smith LXC. The work container can reach it too, without a token; the same exfiltration risk github.com already carries.
- D2 Quota: measured in tokens, not run time.

### Design (parent decisions)

- Telegram: `sendMessage` only, to `SMITH_TELEGRAM_CHAT_ID` (a new secret of the smith LXC) with `SMITH_TELEGRAM_BOT_TOKEN`, through Squid (HTTPS_PROXY). The daemon never calls `getUpdates` or any reading method. A failed send is logged and never stops the cycle; the token never reaches a log line.
- Logs: one JSON object per line on stderr: `level`, `msg` (the same text as before), `issue` (`owner/repo#n`) while the daemon works on that issue or a pull request of `smith/<n>`, and event fields (`event`, `method`, `path`, `status`, tokens). LogQL: `{unit="smith-daemon.service"} | json | issue="JSisques/homelab#154"`.
- Usage: the work container's entrypoint prints, after `opencode run`, one line `smith-usage: <json>` from `opencode stats --all --json` (the container is new each run, so that is this run's use, subagents included). The daemon reads the last such line, logs `event=usage` with the token counts, and leaves those lines out of the quota detection.

## Tasks

- T1 [S1, S2, S3, AC1, AC2, AC3 (unit)] U1 inline: `logs.py` (JSON formatter, issue context), `telegram.py` (send only), usage parsing in the runner, issue context in the daemon and worker, links in the ready message, `__main__` wiring. Status: done (commit 1). RED: collection failed on the missing modules; GREEN: 161 tests, ruff check and format clean. 9 of 9 mutations killed (no link, no issue in lines, usage line in the quota tail, first usage line wins, token in Telegram errors, a failed send stops the cycle, review not under its issue, usage not logged, chat ID not checked).
- T2 [S3, DoD2] U1 inline (one commit with T1: the CI job needs the role and the secret): entrypoint usage line; role (`--telegram-api-url`), `SMITH_TELEGRAM_CHAT_ID` in `ai/lxc.yaml` and `.env.example`, `api.telegram.org` in the Squid allowlist and its `expect`; CI job "smith daemon" (journal read as JSON, a fake Telegram recording every method, one sendMessage with the link, nothing else, the actions and tokens under the issue, every own line JSON); CI step "Check the usage line of a run". Status: done (commit 1). Job "smith daemon" run locally (docker:cli harness, Docker Desktop): PASS; RED with the issue context removed and the log-only notifier: both new checks fail. The usage step run by hand on the published image with the new entrypoint mounted: exit 1 kept, last line `smith-usage: {"sessions":1,...,"steps":1,...}`. actionlint, shellcheck, ansible-lint clean.
- T3 [DoD1] U2 inline: ADR-0071 (amends 0061, 0066, 0068), ai.md (credentials, work container usage line, Notifications, Logs with the LogQL queries, acceptance commands with jq), network.md allowlist, repository.md (Squid config, smith work container, smith daemon checks), post-release checks, decisions README; the `smith_lxc` tftest now pins six keys. Status: done (commit 2). lychee --offline 0 errors; git diff --check clean; tofu test 25 passed.

## Log

- L1 (2026-12-02, user): "TEnemos que hacer la issue https://github.com/JSisques/homelab/issues/154"
- L2 (2026-12-02, user answers): egress "Allowlist api.telegram.org (Recommended)"; quota "Tokens from --format json (Recommended)". Evidence afterwards: OpenCode 2.4.3's `run --format json` reports only the main session's steps (it drops events of other sessions), while `opencode stats --all --json` sums every session, subagents included, with the same `tokens` shape. Tokens still, read from `stats` instead of the run's own output format, which stays unchanged.
- L4 (2026-12-02): independent verifier on 2cdb172: every S#, AC# and DoD# met (AC2 and AC3 live parts are post-release), no blockers. Advisories fixed inline in commit 3: a Telegram answer that is not a JSON object, or an error body that cannot be read, escaped the notifier; a run stopped at its limit could count a usage line the model printed; the ai.md journal command stopped at a non-JSON line. RED 5 tests, GREEN 166, ruff clean. Left as they are: `Smith.pending()` reads and the `cycle failed` line carry no `issue`; the review-push notification, already a notification before this issue, now reaches Telegram. Verifier scratch: scratchpad\verify\.
- L5 (2026-12-02): native review, owner "Review this change"; lenses risk, resilience, reliability; lineage review-c93dc00e1f04007a over f4f286d..dfeae4d. Approved with no correction; acknowledged, authority burned. Non-blocking follow-ups: Telegram egress also open to the work container (R1, accepted as D1); one send attempt, no retry, and the quota message has no GitHub comment beside it, contrary to ADR-0071's wording (R4-001); no CI check of the usage line on the ENGRAM_PROJECT path (R3-001); `cycle failed` has no `issue` (R3-002, R4-002); the "cannot read" test inspects method names (R3-003).
- L6 (2026-12-02, user): "Arregla el adr y crea PR, y esto hazlo tu Before you deploy: add SMITH_TELEGRAM_CHAT_ID ... tienes todo lo necesario en el .env". ADR-0071, ai.md and telegram.py now say a send is not retried and the quota message has no GitHub counterpart (R4-001). Chat ID: smith's bot had no updates; the owner's user ID from the other two bots' chat IDs, checked with a sendMessage from smith's bot that returned ok. Added to the local `.env`. The control LXC copy is pending: SSH to 192.168.0.200 from this PC is refused (no key).
- L7 (2026-12-02, user): "Haz esto utilizando las credenciales del .env". `SMITH_TELEGRAM_CHAT_ID` added to `/etc/deploy-agent/.env` in CT 201, through the Proxmox host with `PROXMOX_ROOT_PASSWORD` (sshpass in a container, password only in its environment); the file stays 600 root:root. Found then, not caused by this issue: `SMITH_ENGRAM_TOKEN` is empty there and in the local `.env`, so the deploy of the `smith` LXC stops until it is issued (step 2 of Managed users).
- L3: Risk: item 2 (a new credential and a new egress domain), item 3 (the journal format the CI job and any reader consume), item 5 (Squid allowlist, role, CI). Independent verifier at the feature's end.
