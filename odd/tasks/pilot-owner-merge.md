# Owner merges pilot pull requests without bypass (#235)

Objective: implement Option B of ADR-0086 for the pilot repositories (`skills`, `portfolio`, `agent-radar`). Branch: `feat/pilot-owner-merge` (from `origin/main`). Delivery: `ask-on-risk`. Test runners: pytest + ruff (Python 3.13, via `python:3.13` Docker locally), `promtool test rules` (Prometheus image of `monitoring/monitoring/compose.yaml`).

## Specs

- S1: "`ai/pilot-repositories/main-ruleset.json` has no `update` rule and `required_approving_review_count: 0`. `deletion`, `non_fast_forward` and \"pull request required\" stay."
- S2: "The ruleset is updated in place in the three pilot repositories (`PUT repos/JSisques/<repo>/rulesets/<id>`). Their other rulesets and branch protection are left as they are."
- S3: "The owner squash-merges a smith pull request in a pilot repository without the bypass checkbox showing up."
- S4: "A direct push to `main` is still rejected, for the owner and for the work App."
- S5: "Every merge to `main` of a pilot repository whose merger is not the owner sends a Telegram notification. The check runs neither in the smith LXC nor with smith's credentials."
- S6: "`docs/domains/ai.md` (\"Protect main of the pilot repositories\" and the credentials acceptance checks) and `docs/post-release-checks.md` describe the new ruleset."
- Out of scope: "Tags and releases the work App can create, still pending since ADR-0066."

Design decisions (user chose the homelab exporter, L2):

- S5 mechanism: a stdlib-only Python script in the monitoring LXC (192.168.0.202), run by a systemd timer every 5 minutes, reads the public GitHub Events API without a token (the three repositories are public, L3), and writes a textfile metric to `/var/lib/alloy/textfile`. A `PushEvent` on `refs/heads/main` whose `actor.login` is not `JSisques` is a merge (or push) by someone else; a smith merge shows as `jsisques-smith[bot]` (L3). A Prometheus rule fires and the existing Alertmanager `telegram` receiver delivers it.
- Assumption A1: the merge alert keeps firing while the latest non-owner update of `main` is less than 7 days old; the owner acknowledges it with an Alertmanager silence.
- Assumption A2: a stale or failing check alerts too (`PilotMergeCheckStale`), so the detection cannot fail silently.
- S2 and S3 act on GitHub and need the owner: S2 runs only with explicit authorization of the remote `PUT`; S3 is a manual check of the owner after S2.

## Tasks

| ID | Specs | Files | Route | Risk | Status | Commit |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | S1, S2 (docs), S6 | `ai/pilot-repositories/main-ruleset.json`, `docs/domains/ai.md` (Protect main section) | delegated (full delegation) | none (file applied manually; the permission change itself is T6) | done | 7c1fb77 |
| T2 | S4, S6 | `docs/domains/ai.md` (credentials acceptance checks), `docs/post-release-checks.md` | delegated | none (docs) | done (also restored the ruleset name, L5) | c179b04 |
| T3 | S5 | `platform/roles/pilot_merges/files/pilot-merges-metrics.py`, `monitoring/pilot-merges/{pyproject.toml,requirements-dev.txt,tests/test_metrics.py}`, `.github/workflows/ci.yml` (PROJECTS), `docs/repository.md` (Python row) | delegated | item 5 (CI list; one project added to the existing loop) | done (RED 3 failed → GREEN 4 passed; real API run exit 0) | 36fac18 |
| T4 | S5 | `monitoring/monitoring/prometheus/rules/pilot-merges.yaml`, `monitoring/tests/pilot-merges.yaml`, `docs/domains/monitoring.md` | delegated | none | done (RED with broken expressions → GREEN, 11 promtool test files pass) | e79e6b2 |
| T5 | S5 | `platform/roles/pilot_merges/{tasks/main.yaml,files/pilot-merges-metrics.service,files/pilot-merges-metrics.timer}`, `monitoring/lxc.yaml` | delegated | item 5 (deploy; new role opted in by one LXC) | done (ansible-lint 26.11.1 exit 0; systemd-analyze verify exit 0) | ddb4679 |
| T6 | S2, S3 | GitHub rulesets of the three repositories | owner / authorized remote | item 2 | S2 done (L7); S3 pending owner's manual merge | remote |

## Log

- L1 (2026-12-12): input: full delegation of https://github.com/JSisques/homelab/issues/235. Issue body quoted in Specs.
- L2: user answered "Homelab exporter (Recommended)" for where the merge alert runs.
- L3: `gh api repos/JSisques/<repo>` → all three `public`. Events API on the three repositories: every `PushEvent` on `refs/heads/main` in the window has actor `JSisques`; smith appears as `jsisques-smith[bot]`.
- L4: exploration: the ruleset is applied manually (only `docs/domains/ai.md:379-388`), no test covers it. Template for script + timer: `platform/roles/tailscale` (files/, tasks/main.yaml:177-208) with tests in `network/tailscale/tests`. Monitoring LXC has no `lxc_roles`, runs Alloy, has no proxy nor firewall.
- L5: T1 renamed the ruleset; ADR-0086:18 says "The ruleset is updated in place, under the same name." T2 restored `smith: only the owner updates main` in the JSON and docs.
- L6: final verify: S1, S4, S5 pass; S2 fail B1 (`portfolio` had no `smith:` ruleset, the documented PUT loop sent an empty id); advisories A1 (`require_extra_approval_for_unattributed_changes` default, check in S3), A2 (one events page), A3 (60 req/h unauthenticated). Regression probes returned for the tests.
- L7 (2026-12-12): user authorized T6 ("Hazlo si", after T6 and the `portfolio` creation were explained). Backup of the previous rulesets in the session scratchpad. `PUT skills/rulesets/28618475`, `PUT agent-radar/rulesets/28618476`, `POST portfolio/rulesets` → 29362214. Readback: all three `active`, rules `deletion,non_fast_forward,pull_request`, 0 approvals, bypass `RepositoryRole/pull_request`; other rulesets untouched.
- L8: user asked to open the PR when everything is done ("Cuando tengas todo crea la PR").
- L9: B1 corrected (1666b07, 36d475e); verifier probes added as tests (8c6ae7b, both already green: regression pins). Recheck limited to B1: resolved; S2 and S6 met. Final status: S1, S2, S4, S5, S6 met; S3 pending the owner's manual squash-merge (watch A1). Delivery: one PR (`exception-ok`, ~720 lines; the repository has no size gate and merged #261 at +979).
