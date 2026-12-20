---
title: "ADR-0068: smith's daemon is a systemd service with Debian's python3-cryptography, and reads who changed an issue from its timeline and its edit history"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0068: smith's daemon is a systemd service with Debian's python3-cryptography, and reads who changed an issue from its timeline and its edit history

- **Status:** Accepted. Amended by [ADR-0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md): the daemon runs as UID 1000 in the docker group with a state directory, and comments edited by anyone but the owner never reach a prompt
- **Date:** 2026-12-01
- **Builds:** [ADR-0030](0030-hermes-issue-to-pull-request-agent.md) and [ADR-0058](0058-smith-agent-daemon-and-work-container.md), on how the daemon is installed, how it signs in to GitHub, and how it reads each rule from GitHub

## Decision

**Code and install.** The daemon is [`ai/smith/daemon/`](../../ai/smith/daemon/), Python with the Python 3 of Debian 13. The `smith_daemon` role, which `smith` lists in `lxc_roles`, copies its files to `/opt/smith-daemon` and runs it as `smith-daemon.service`, as the [approval bot](0062-approval-bot-systemd-service-with-buttons.md) runs. Every release deploys it, like any LXC role.

**One dependency: Debian's `python3-cryptography`.** A GitHub App signs in with a JWT signed with RS256, and the standard library has no RSA. The role installs it with apt, through the egress proxy.

**A long-running service, not a timer.** It sleeps 5 minutes while idle and polls again at once after finishing work ([ADR-0030](0030-hermes-issue-to-pull-request-agent.md)). It runs as a dynamic user with no write access: systemd reads the secrets file before dropping privileges. GitHub is reached through the egress proxy, set as `HTTPS_PROXY` from `egress_proxy` in the inventory.

**How each rule is read from GitHub:**

| Rule | Read from |
|------|-----------|
| Allowed repositories | The installations of the work app, `jsisques-smith`. Its Client ID is the JWT issuer |
| Who applied `smith` | The last `labeled` event for `smith` in the issue timeline. Any other actor, smith's own app included, and the issue is skipped and logged |
| Later edits | Body edits from `userContentEdits` of the GraphQL API, and title changes from `renamed` events in the timeline. The REST API does not list body edits. An edit or rename by anyone but the owner after the last `smith`, or in the same second, blocks |
| Sections | A Markdown heading of any level named `Goal`, `Acceptance criteria` or `Out of scope`, without case or a trailing colon, outside code blocks. An empty section, or `_No response_` from an issue form, is missing |
| Comments | Only the owner's reach the work prompt, which holds the title, the body and those comments |

**Blocking.** smith first comments `smith is blocked: <reason>` on the issue and notifies, so a label write that fails afterwards never leaves the owner without the reason. Then it removes `smith:working` if present and applies `smith:blocked` again even if the issue had it. A blocked issue is judged again only when the owner applies `smith` after the last `smith:blocked`. Applying `smith:blocked` again keeps it newer than the owner's `smith`, so an issue still wrong is blocked once, not on every poll.

**Work order.** The issue labelled `smith:working`, then the review queue, then the oldest labelled issue across the repositories. `smith:working` alone proves nothing, since smith's own app can apply it: the issue in progress is checked again on every poll, and if `smith` is gone, was last applied by someone other than the owner, or is older than `smith:blocked`, smith removes `smith:working` and does not work on it.

**Errors.** A request GitHub refuses, that does not reach it, or whose answer is not JSON, such as an error page of the proxy, is logged as `github failed`. Any error ends the poll with its trace in the journal, and the next poll comes after the interval.

**Log.** Every GitHub request is logged before it is sent and again with its result: `github attempt`, `github done` with the status, or `github failed`. Tokens never are. The journal reaches Loki through Alloy ([ADR-0005](0005-deploy-observability.md)).

**Until [#153](https://github.com/JSisques/homelab/issues/153) and [#154](https://github.com/JSisques/homelab/issues/154):** the issue taken stays `smith:working`, because no work container runs yet; the review queue is empty; a notification is a `notify` line in the journal, and the owner sees the comment on the issue.

## Context

- [ADR-0058](0058-smith-agent-daemon-and-work-container.md) asks for the daemon to be installed like the deploy agent: by Ansible, in Python, with the Python of Debian. The deploy agent runs from a clone of its own because it deploys itself ([ADR-0045](0045-agent-installed-by-ansible-runs-from-its-clone.md)). The daemon is deployed by the deploy agent, like the approval bot.
- An issue form enforces its sections only on the website. An issue made through the API or `gh` has whatever headings its author wrote.
- The REST timeline lists labels and title changes with their actor, but not body edits. GraphQL's `userContentEdits` lists them with their editor, and an installation token reads it.
- Adding a label an issue already has makes no new timeline event, so blocking an issue already blocked needs a removal first.
- Each poll costs, per labelled issue, a timeline page and a GraphQL query, far below the 5,000 requests per hour of an installation token.

## Consequences

- The daemon's code changes with any release, and the `smith daemon` CI check runs it with Debian's `python3-cryptography`, so a dependency upgrade that breaks signing fails there.
- An issue edited by someone else needs the owner to remove `smith` and apply it again.
- smith sees at most the last 100 body edits of an issue. Older ones happened before the label, unless the issue was edited 100 times since.
- Until #153, smith takes one issue and stays on it. Testing on the server leaves that issue `smith:working`: remove `smith` and `smith:working` by hand to free it.
- The daemon cannot use Docker yet. Running the work container in #153 changes its user.
- **Left for [#153](https://github.com/JSisques/homelab/issues/153), before the prompt reaches a model:** a comment is filtered by its author, not by who last edited it, so someone with write access who edits one of the owner's comments changes text the prompt carries as the owner's. GraphQL lists comment edits as it lists body edits.
- The daemon's environment holds every secret of the LXC, since systemd reads the whole secrets file. Today it reads only the work app's key; the others are the daemon's by [ADR-0058](0058-smith-agent-daemon-and-work-container.md), and #153 passes the work container only its three.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Run from a clone, like the deploy agent | Only the deploy agent deploys itself. A clone would need the deploy agent to update it, which a role already does |
| `openssl dgst -sign` from Python | The key would go to a file or a pipe for every token, and errors come back as text to parse |
| PyJWT or cryptography from pip | pip on the LXC, outside apt and its updates, for what one Debian package covers |
| A systemd timer every 5 minutes | It cannot poll at once after finishing work |
| Trusting that the `smith` label is present | smith's own app can apply labels ([ADR-0030](0030-hermes-issue-to-pull-request-agent.md)) |
| Comparing the issue's `updated_at` with the label | A comment or a label also updates it, so every comment would block |
| Root, as the approval bot runs | The approval bot writes Squid's files and reloads Squid. The daemon writes nothing locally |
| Blocking again on every poll while the issue is still wrong | One comment and one notification every 5 minutes |
