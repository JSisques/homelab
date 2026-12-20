---
title: "ADR-0043: The agent finds the changed containers by comparing snapshots read through the host"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0043: The agent finds the changed containers by comparing snapshots read through the host

- **Status:** Accepted
- **Date:** 2026-11-29
- **Extends:** [ADR-0021](0021-agent-polling-and-health-check.md), which defines a healthy container and the 10-minute timeout without saying how the agent reads the containers or knows which ones changed, and [ADR-0042](0042-deploy-lock-and-apply-steps.md), whose steps it completes

## Decision

| Topic | Decision |
|-------|----------|
| How the agent reads the containers | The playbook [`platform/health.yaml`](../../platform/health.yaml), with every `<domain>/lxc.yaml` as inventory. It reaches each LXC as `platform/base.yaml` does, through the host with `pct exec` ([ADR-0038](0038-ansible-reaches-lxc-through-the-host.md)), runs `docker inspect` of every container, and writes the result to a temporary directory in the `control` LXC. It changes nothing |
| Which containers changed | A snapshot is read after the checkout and before `tofu apply`. After the playbooks, a container whose ID was not in that snapshot is one the deploy changed: Docker Compose recreates a container, with a new ID, whenever its image or configuration changes |
| An LXC not read before the deploy | Counts as having no containers, so every container in it is checked. That is the case of an LXC that OpenTofu creates in the same release |
| Polling | One read every **10 seconds**, until every changed container is healthy or **10 minutes** have passed ([ADR-0021](0021-agent-polling-and-health-check.md)). A read in which any LXC could not be read decides nothing |
| Healthy | Status `running`, not `restarting`, and health `healthy` when the image defines a `HEALTHCHECK` ([ADR-0021](0021-agent-polling-and-health-check.md)) |
| Restart loop | A changed container with a `RestartCount` of **3** or more. The version fails at once, without waiting for the timeout |
| A changed container that disappears | Not healthy |
| No container changed | The deploy is OK at once |
| Failed health check | The tag is appended to `failed-versions` ([ADR-0041](0041-failed-versions-record.md)), the agent exits `1`, and `deployed-version` is not written |
| Deployed version | Written once the health check passes, no longer right after the last playbook ([ADR-0042](0042-deploy-lock-and-apply-steps.md)). The deploy lock is held until then |

## Context

ADR-0021 decides what healthy means and how long to wait, for the containers a deploy changed. It does not say how the agent, in the `control` LXC, sees containers that run in other LXC, nor how it tells which ones the deploy changed.

## Reasoning

| How to read the containers | Verdict |
|----------------------------|---------|
| A playbook over `pct exec` | **Chosen.** No new credential: the host password the agent already has for Ansible is enough. A `raw` task needs no Python, so it also reads an LXC the base role has not configured yet |
| `ssh root@host pct exec ... docker inspect` from Python | Needs an SSH key: the standard library cannot log in with a password, and ADR-0038 avoids a second credential |
| The Docker API over TCP in every LXC | Opens a port that gives root in the container to anyone on the LAN |

| How to know what changed | Verdict |
|--------------------------|---------|
| Compare container IDs before and after | **Chosen.** Works for any way a container is started, without asking Ansible or Compose what they did |
| Parse what Ansible reports as changed | Ties the agent to the output of every role, and a role that starts a container through a script reports nothing reliable |

| Restart loop | Verdict |
|--------------|---------|
| 3 restarts, then fail at once | **Chosen.** A container that has crashed three times is not starting slowly: waiting out the 10 minutes would only delay the alert. One or two restarts, such as an application started before its database, are tolerated |
| Treat it like any other unhealthy container | The version would fail only at the timeout, 10 minutes later |

## Consequences

- A healthy deploy finishes within one or two reads, usually seconds after the last playbook.
- Every read runs `ansible-playbook`, which takes a few seconds; its output is not shown, since it would repeat every 10 seconds.
- A container meant to run once and exit, such as a migration job, never counts as `running`: a release that adds one fails its health check after 10 minutes. Such a job has to run inside a container that stays up, or this decision has to change.
- A release whose LXC cannot be read for 10 minutes fails its health check, like a release whose containers do not become healthy.
- A container that was changed by the deploy and fails later is not the agent's concern: monitoring alerts on it ([ADR-0021](0021-agent-polling-and-health-check.md)).

## Alternatives rejected

See [Reasoning](#reasoning).
