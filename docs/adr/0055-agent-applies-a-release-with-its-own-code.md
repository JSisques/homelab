---
title: "ADR-0055: The agent applies a release with the code of that release"
owner: TBD
sources:
  - TBD
verified: 4fbc7a3
status: current
---
# ADR-0055: The agent applies a release with the code of that release

- **Status:** Accepted
- **Date:** 2026-11-30
- **Extends:** [ADR-0042](0042-deploy-lock-and-apply-steps.md), whose steps run in the process that checked out the tag, and [ADR-0045](0045-agent-installed-by-ansible-runs-from-its-clone.md), under which a release updates the agent only for the next run

## Decision

| Topic | Decision |
|-------|----------|
| When | Right after `git checkout` of the release tag, under the deploy lock, before any other step |
| How | The agent prints `starting the agent of <tag>` and replaces itself with `os.execv`: the same interpreter runs `python -m deploy_agent` with the same options and `--deploy <tag>`. Python loads the code now on disk, the agent of the tag |
| What the new process does | Everything after the checkout: the snapshot, `tofu`, the playbooks, the health check, `deployed-version` or `failed-versions`, the metrics. Its messages and exit statuses are those of [control.md](../features/deploy-agent/operations.md#release-apply) |
| The lock | The new process takes over the lock only if it holds `<tag>`, then reads the `.env`, and removes the lock when the deploy ends, also when the `.env` is not valid for the release. Without such a lock, `--deploy` runs no step: `the deploy lock <path> does not hold <tag>`, exit `1`, and the run still writes its metrics, like every run ([ADR-0005](0005-deploy-observability.md)) |
| It cannot start | `release <tag> is not deployed: cannot start the agent of <tag>: <reason>`. The lock is removed and the version is not marked as failed, so the next run tries again, like any failed step |
| The contract | Every release from this one on accepts `--deploy <tag>` and the five options of the unit, with the meaning above |

## Context

The agent runs from its own clone and checks out each release tag in it ([ADR-0045](0045-agent-installed-by-ansible-runs-from-its-clone.md)). Python had already loaded the agent's modules, so the checkout changed the files on disk but not the code running. The steps that applied a release were those of the deployed version, not those of the release.

`v0.2.0` added `platform/services.yaml` to the steps ([#99](https://github.com/JSisques/homelab/issues/99)). The `v0.1.0` agent deployed it without that step: the `monitoring` LXC got its base, and none of its services. The run ended with `v0.2.0 deployed`, and the `v0.2.0` agent that ran next found nothing to deploy. Any release that adds, removes or reorders a step had the same gap.

## Reasoning

| How the release's code runs | Verdict |
|-----------------------------|---------|
| `os.execv` into `python -m deploy_agent --deploy <tag>` | **Chosen.** One process, the PID systemd tracks, so `TimeoutStartSec`, `SIGTERM` and the oneshot unit behave as before. The output goes to the same journal, in order. The deployed agent decides only what it must: whether to deploy, and which tag |
| A child process, and the old agent waits for its result | Two processes during each deploy, and an interface for the result between the code of two releases: exit statuses or a file, plus the messages each side prints |
| Reload the modules with `importlib.reload` | Objects of the old modules stay in memory, and a module the release adds or removes is easy to miss |
| Document it, and leave the gap | Every release that changes a step would need a second release to apply it, and nothing would warn that the first one deployed without it |

## Consequences

- A release is applied with its own steps, including one it adds: what CI tests is what the server runs.
- The first release with this change is still applied by the agent before it, and the change takes effect from the release after it.
- `--deploy` is a contract between releases: a later release must keep accepting it, and the options it is passed with, or the agent before it cannot start it. The deployed agent never starts an older release ([ADR-0039](0039-deployed-version-record.md)).
- A first deploy from a clone of `main` starts the agent of the latest release. A release older than this one does not accept `--deploy`: its agent exits `2` with `unrecognized arguments: --deploy <tag>`, writes no metrics and leaves the lock until systemd removes `/run/deploy-agent` as the unit stops. Every run fails the same way until a release with this change is the latest.
- The agent must run with `PYTHONPATH` pointing at the clone, as the unit sets it. With the agent installed as a package, `python -m deploy_agent` would load the installed code, not the tag's.
