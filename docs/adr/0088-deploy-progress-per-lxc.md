---
title: "ADR-0088: An Ansible callback publishes which LXC each playbook of a deploy has finished"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0088: An Ansible callback publishes which LXC each playbook of a deploy has finished

- **Status:** Accepted
- **Date:** 2026-12-04
- **Amends:** [ADR-0087](0087-deploy-progress-textfile.md), whose progress names the step but not the LXC inside it. Implements the second row of [ADR-0079](0079-deploy-progress-while-a-release-is-applied.md) ([#226](https://github.com/JSisques/homelab/issues/226))

## Decision

| Topic | Decision |
|-------|----------|
| How the agent learns it | A notification callback, **`deploy_progress`**, in [`control/agent/src/deploy_agent/callback_plugins/`](../../control/agent/src/deploy_agent/callback_plugins/deploy_progress.py). The agent enables it, through the environment, for the `--check --diff` and the real run of `host.yaml`, `base.yaml` and `services.yaml`, and for nothing else. It rewrites `deploy-progress.prom` itself, with the current step from `deploy-steps`, each time an LXC changes state |
| The LXC plays | The play of every LXC in `platform/base.yaml` and `platform/services.yaml` runs with **`strategy: free`**, so each LXC goes through its tasks at its own pace and finishes on its own. Its last task, in `post_tasks`, is tagged `deploy_progress_done`: an LXC that reaches it is done. `meta: end_host`, which ends an LXC without services in `services.yaml`, sends the callback no event, so a task with the same tag and condition runs just before it |
| States | `pending` until its first task starts; `running`; `done` at the tagged task; `failed` when a task fails on it and is not ignored, or it is unreachable. A task that starts after a failure, in a `rescue` or `always` section, makes it `running` again. At the end of the playbook, Ansible's own count settles each LXC as `done` or `failed`. The implicit `localhost` of the play that reads the repository is left out |
| `deploy_in_progress_host_info{host="grafana",state="done"} 1` | Each LXC of the running playbook, and its state. Absent outside the playbook steps |
| `deploy_in_progress_hosts{state="done"} 4` | How many LXC are in each of the four states; their sum is the total. Absent outside the playbook steps |
| The next step | Leaves the LXC out: they belong to the playbook that ended |
| The output | Ansible's default callback still writes the playbook's output to the agent's log. The new callback writes nothing to it |
| A file that cannot be written | As [ADR-0087](0087-deploy-progress-textfile.md): reported on stderr, `cannot write the progress to <directory>: <reason>`, and the playbook goes on |
| The check | `Deploy progress callback` runs the callback with a real `ansible-playbook`, the `ansible-core` of Debian 13, the one the agent runs ([ADR-0045](0045-agent-installed-by-ansible-runs-from-its-clone.md)): one LXC fails, one finishes, and a third goes on only once the progress shows both |

## Context

With Ansible's default `linear` strategy, every task runs on every LXC before the next one starts, so all of them finish together, at the end of the play: "done" would never change during `base.yaml`. Its 30 minutes, of the 38 a 0.3 release took, were one opaque step ([ADR-0079](0079-deploy-progress-while-a-release-is-applied.md)). The `free` strategy of `ansible-core` 2.19 sends no event when an LXC finishes, so the callback needs a last task to recognise.

## Reasoning

| Option | Verdict |
|--------|---------|
| `strategy: free` and a callback | **Chosen** by the owner (2026-12-04). Each LXC finishes on its own, and the callback sees each task start, fail and end on each LXC. A failing LXC stops alone, as with `linear`, and the playbook still fails |
| Keep `linear`, publish the task number | Rejected: the LXC would all be done at the same moment, at the end |
| One `ansible-playbook --limit` per LXC | Rejected: the LXC would run one after another instead of five at a time, and `base.yaml` could pass systemd's hour |
| Reading the playbook's output as it streams | Rejected: the agent would have to parse Ansible's human output, and with `free` it names no LXC as finished either |
| The callback reports to the agent, which writes the file | Rejected: the agent waits for the playbook; the callback writes the file the same way and with the same code |

## Consequences

- With `free`, the output of the LXC interleaves: a `TASK` header can be followed by results of several tasks, each line naming its LXC as today.
- A `run_once` task in these plays would run on every LXC. None uses it; ansible-lint's `run-once[play]` warning is skipped for these two plays only, in `.ansible-lint-ignore`.
- A task added after the tagged one in `post_tasks` runs after the LXC is published as done. The agent's tests fail when the tagged task is not the last of the play.
- The callback reads the play's hosts through Ansible's inventory, which is not a public interface: an `ansible-core` upgrade that changes it fails the `Deploy progress callback` check, and on the LXC Ansible turns the callback's error into a `[WARNING]` line and runs the playbook on. A callback that cannot be loaded would stop the playbook instead, so one that cannot import the agent's code turns itself off, with a `[WARNING]` that says so during a deploy.
- The first release with this code is started by an agent without it; the agent of the release, which has it, runs the playbooks with the callback from that same deploy.
