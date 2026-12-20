---
title: "ADR-0074: smith commits as the owner, on branches named after the first commit"
owner: TBD
sources:
  - TBD
verified: e4d4ef2
status: current
---
# ADR-0074: smith commits as the owner, on branches named after the first commit

- **Status:** Accepted. Amends [ADR-0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md). Amended by [ADR-0080](0080-redo-a-smith-issue-by-closing-its-pull-request.md): an issue whose pull request the owner closed without merging, and labelled `smith` again, is redone
- **Date:** 2026-12-03

## Decision

**The owner's identity on every commit.** Before each run, for an issue or for review work, the daemon writes the owner's name and noreply email to the config of `work/`, instead of the bot's. Both come from `GET /users/JSisques`: the profile name, or the login when it has none, and `<id>+JSisques@users.noreply.github.com`. Git takes the author and the committer from them, so GitHub shows the commits as the owner's. The work App still pushes and opens the pull request with its installation token: the pull request's author stays `jsisques-smith[bot]`, and no credential of the owner reaches the `smith` LXC.

**The branch is named after the run's first commit.** An issue's run commits on a local branch, `smith-work`, that is never pushed under that name. After the run, the daemon pushes the commits to `<type>/<n>-<slug>`, from the subject of the first new commit, which is also the pull request's title:

| Part | From the subject |
|------|------------------|
| `type` | The Conventional Commits type, lowercase, without its scope or `!`. `chore` when the subject is not a Conventional Commit |
| `n` | The issue number |
| `slug` | The description, lowercase, accents removed, every run of characters other than `a-z0-9` replaced by `-`, at most 48 characters cut at a `-`. Without it, the branch is `<type>/<n>` |

`feat(skills): add post-release-checks skill` for issue 34 is `feat/34-add-post-release-checks-skill`. Review work pushes to the pull request's existing head, whatever its name.

**smith's work is recognised by its author and the issue its head names.**

| Question | Answer |
|----------|--------|
| Which issue a head names | `<word>/<n>` or `<word>/<n>-<slug>`, lowercase. `smith/<n>` of earlier releases still matches |
| Which pull requests are smith's | Those authored by `jsisques-smith[bot]` whose head names an issue. The review queue reads only those |
| Whether an issue is taken again | Not when a pull request of smith, in any state, names it |
| Whether an issue is blocked before a run | When a branch names it and no pull request of smith does: an earlier push without its pull request, or a branch someone started by hand. The comment names the branch |

## Context

The owner wants smith's work to look as if they had made it, and branches named like their own, `feat/` and `fix/`, instead of `smith/<n>` (2026-12-03). The commits carried `jsisques-smith[bot]` and its noreply email ([ADR-0070](0070-smith-runs-the-work-container-and-works-its-pull-requests.md)).

GitHub attributes a commit to the account whose email it carries, so the identity in the clone's config is enough. The type of a change is known only once the model has committed: the daemon names the branch at push, from the commit the pull request is already titled with. `agent-radar#19` and `skills#35` were open from `smith/9` and `smith/34` when this changed.

## Consequences

- Nothing in a commit tells smith's work from the owner's. Only the pull request's author, `jsisques-smith[bot]`, and its attempt comments do.
- The commits are not signed, as before: GitHub shows them without **Verified**.
- The open `smith/<n>` pull requests keep being worked on their branch, and their issues are not taken again.
- An issue the owner started on a branch named after it is blocked instead of run, with the branch in the comment.
- Finding smith's pull requests reads every pull request of the repository, in every state, and every head, instead of one name. The pilot repositories have a few dozen of each.
- An issue whose pull request was deleted while its branch was kept is blocked before it runs, as before, whatever type that branch has.

## Alternatives rejected

| Alternative | Why not |
|-------------|---------|
| Pushing and opening the pull request with a token of the owner, so the pull request is theirs too | The owner is an admin and bypasses the rulesets of the pilot repositories ([ADR-0066](0066-smith-credentials-and-pilot-branch-rulesets.md)), so smith could update `main`, and the LXC would hold a token to every repository of the account |
| The owner as author, the bot as committer | The owner chose commits indistinguishable from their own |
| `<type>/<n>`, without the slug | The branch would not say what it is about |
| Naming the branch before the run, from the issue's title | The title says what is asked, not whether the change is a `feat` or a `fix`; the first commit says both, and is the pull request's title |
