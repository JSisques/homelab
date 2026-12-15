# Check-mode reads in the dry runs of host.yaml and base.yaml (#296)

Objective: the read-only tasks whose output a later task parses also run under `--check`, so the dry runs of `host.yaml` and `base.yaml` reach the end. Branch: `fix/host-check-mode-reads`. Delivery: `single-pr`. Test runner: pytest of `control/agent` (text checks on the playbooks, as `tests/test_maintenance_reboot.py`) plus ansible-lint.

## Specs

- S1: "`check_mode: false` on the read-only tasks whose output a later task parses (`changed_when: false`): `host.yaml:139` and `platform/roles/base/tasks/main.yaml:118`, and the registry rule read (`main.yaml:126`) for the same reason". Here: `host.yaml:139` "Read the datacenter and host firewall options".
- S2: same as S1 for `platform/roles/base/tasks/main.yaml:118` "Read the egress proxy the Docker daemon uses" and `main.yaml:126` "Read the rule that keeps containers off the registry port".
- S3: "Same review for any other read-only `command`/`shell` task of the playbooks and roles whose output a later task parses". Explorer findings (L3): `host.yaml:93` (`pvesm status --storage nas`, used by `when: nas_storage.rc != 0` at :116) and `host.yaml:232` (`lsmod`, used by `'wireguard' not in lsmod.stdout` at :239). Everything else either already has `check_mode: false`, uses `when: not ansible_check_mode` with guarded consumers, or has no later consumer (out of scope).
- S4: Acceptance: "`ansible-playbook --check --diff platform/host/host.yaml` exits `0` against the host" and "The next deploy's journal has no `from_json` failure, neither in the dry run of `host.yaml` nor in that of `base.yaml`". These can only be observed against the real host and on the next deploy; locally they are covered by structural tests and ansible-lint (assumption).
- Out of scope (verbatim): "`No package matching 'docker-ce' is available` on an LXC's first deploy, since its Docker repository is not added in check mode."

## Tasks

T# | S# | files | risk | status | commit
T1 | S1, S3 | platform/host/host.yaml, control/agent/tests/test_check_mode_reads.py | none | done (RED 3 failed, GREEN 28 passed, ansible-lint 0) | 7e2aa52
T2 | S2 | platform/roles/base/tasks/main.yaml, control/agent/tests/test_check_mode_reads.py | none | done (RED 2 failed, GREEN 30 passed, ansible-lint 0 failures) | 1a7df58

## Log

- L1 (2026-12-15) original input: "Full Delegation Mode. Input: https://github.com/JSisques/homelab/issues/296". The issue was edited during exploration; the specs quote the edited version, titled "Read the state that check mode needs in the dry runs of host.yaml and base.yaml".
- L2: Worktree `homelab-worktrees/host-check-mode-reads` from `origin/main` 11e42e0.
- L3: Explorer map. Repo convention: `check_mode: false` with a comment like "Read-only, so it also runs with --check" (`platform/host/network.yaml:18-23`, `platform/roles/tailscale/tasks/main.yaml:86-88`). Read guards that parse only their own output (base :147, :155, alloy :111, squid, pilot_merges, smith_daemon) are left as they are: S3 only covers output that a later task parses. Unverified: whether `platform/services.yaml:231-233` loops over the `results` of a task skipped in check mode. That task is not a read-only command, so it is outside S3.
- L4: T1 7e2aa52 and T2 1a7df58 passed the gate (diff inside the allowed files, pytest re-run by the parent). Known edge: on an LXC's first deploy in check mode, Docker is not installed yet, so `docker info` now runs and fails. That case already fails earlier on the out-of-scope `docker-ce` error.
- L5: Final verify over 11e42e0..998df0d. S1 pass, S2 pass, S3 pass (all 32 `register:` reviewed, none missed). S4 is not locally verifiable (needs the real host and the next deploy). No blockers. The new tests fail on the base (5 failed); on HEAD, 30 pass and ansible-lint exits 0. Advisory: a dry run on an LXC with Docker installed but stopped now fails at `docker info` and not at `from_json` (the same task, failing as before).
