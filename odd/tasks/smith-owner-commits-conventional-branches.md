# smith commits as the owner on conventional branches

Objective: smith's commits carry the owner's GitHub identity as author and committer, and its branches are `<type>/<issue>-<slug>` instead of `smith/<n>`.
Branch: `fix/smith-owner-commits-conventional-branches` (renamed from `feat/`, L8). Delivery: `ask-on-risk`. Test runner: pytest and ruff in `ai/smith/daemon/` (CI job "Python"); the CI job "smith daemon"; lychee --offline.

## Specs

- S1. Commit identity: "me gustaría que saliera con mi cuenta de github com,o si los hubiese hecho yo". Chosen option: "Autor y committer tú": "Los commits son indistinguibles de los tuyos." The daemon writes the owner's identity to the clone's git config before each run (issue and review work): `user.name` = the owner's GitHub profile name, or the login when it has none; `user.email` = `<owner id>+<owner login>@users.noreply.github.com`, both read from `GET /users/<owner>`. The bot's identity is no longer written. No credential of the owner is used: the work App still pushes and opens the pull request, so the pull request author stays `jsisques-smith[bot]`.
- S2. Branch name: "no quiero ramas tipo smith/ si no conventional tipo feat/ fix/ etc etc". Chosen format: "tipo/n-slug": "Por ejemplo feat/9-open-a-subagent-session. El tipo y el texto salen del primer commit del run, que también es el título de la PR, así que rama, PR y commit coinciden. El daemon decide el nombre al hacer push, cuando ya sabe qué tipo de cambio es."
  - The head of a new pull request is `<type>/<issue number>-<slug>`, from the subject of the first new commit of the run (the pull request title): `type` is its Conventional Commits type, lowercase, without scope or `!`; `slug` is its description, lowercased, accents removed, every run of characters other than `a-z0-9` replaced by `-`, trimmed of `-`, cut at a `-` to at most 48 characters. Assumption: a subject that is not a Conventional Commit gives type `chore`; an empty slug gives `<type>/<n>`.
  - The work branch inside the clone is local only; the remote name is decided after the run, at push.
  - Review work pushes to the pull request's existing head, whatever its name.
- S3. Recognising smith's work without the `smith/` prefix:
  - A head ref names issue `n` when it matches `<lowercase word>/<n>` or `<lowercase word>/<n>-<slug>`; `smith/<n>` still matches, so the open pull requests from `smith/9` and `smith/34` keep being worked and their issues are not taken again.
  - smith's pull requests are those whose author is the work App's bot login and whose head names an issue; the owner's own `feat/...` pull requests are never smith's.
  - An issue is not taken again when a pull request of the bot, in any state, has a head naming it (replaces the `smith/<n>` head lookup).
  - Before a run, an issue is blocked when a branch naming it exists without such a pull request (replaces `has_branch(smith/<n>)`); the comment names the branch.
- S4. Docs: a new ADR that amends ADR-0070 (identity and branch), its row in the decisions index, `docs/domains/ai.md`, `docs/repository.md` (the "smith daemon" CI check), `docs/post-release-checks.md` (the #153 item that names `smith/<n>`), and the comments of the daemon that name `smith/<n>`.

## Tasks

- T1 [S1-S4] inline (L6: the owner asked for no subagents; the delegated writer was cancelled before any edit): daemon code and tests in `ai/smith/daemon/`, the "smith daemon" job of `.github/workflows/ci.yml`, ADR-0074 and docs. Status: done, commit below. RED: test_rules import error (`branch_name`), 30 failing tests elsewhere; GREEN: 193 passed, ruff check and format clean.
- T2 independent verifier (Risk: item 3, smith's branch and pull request recognition that the review queue and the take rules consume). Status: skipped by the owner's instruction (L6); replaced by a read-only check of the real API (L7) and CI on the pull request.

## Log

- L1 (2026-12-03, user): "pero me estoy dando cuenta de que los trabajos hechos con smith salen como jsisques smith en los commits, me gustaría que saliera con mi cuenta de github com,o si los hubiese hecho yo"
- L2 (2026-12-03, user, on the identity question): "La 2 y no quiero ramas tipo smith/ si no conventional tipo feat/ fix/ etc etc"
- L3 (2026-12-03, user, on the branch format question): "tipo/n-slug (Recomendado)"
- L4 (2026-12-03): rejected alternative: pushing with an owner token. The owner is admin and bypasses the pilot rulesets, so smith could write `main`, and the LXC would hold a token to every repository (ADR-0066).
- L5 (2026-12-03): open pull requests `agent-radar#19` (`smith/9`) and `skills#35` (`smith/34`) exist; S3 keeps them recognised.
- L6 (2026-12-03, user): "No uses subagentes hazlo tu"
- L7 (2026-12-03, evidence): pytest 193 passed; ruff check and format clean; actionlint clean on ci.yml; lychee --offline 0 errors on the changed docs; git diff --check clean. Real API, read-only: `GET /repos/JSisques/skills/git/matching-refs/heads/` lists every head (`smith/34` names #34, `feat/skills-package` names none); `pulls?state=all` gives `user.login` `jsisques-smith[bot]` for smith's pull requests. Not run locally: the "smith daemon" CI job (systemd container), left to CI on the pull request.
- L8 (2026-12-03, user): "Puedes hacer los cambios de https://github.com/JSisques/homelab/pull/195 como fix mejor?" The commit and the pull request title use `fix(ai)`, and the branch is renamed to `fix/smith-owner-commits-conventional-branches`.
